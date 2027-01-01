def _has_invalid_control(text: str) -> bool:
    return any(
        (ord(ch) < 0x20 and ch not in "\n\r") or
        ord(ch) == 0x7F or
        0x80 <= ord(ch) <= 0x9F or
        ord(ch) in (0xFFFE, 0xFFFF)
        for ch in text
    )


def _mentions_key(code: str, unquoted: str, key: str) -> bool:
    pos = 0
    while True:
        found = unquoted.find(key, pos)
        if found == -1:
            break
        after_pos = found + len(key)
        after = unquoted[after_pos] if after_pos < len(unquoted) else ""
        prefix = unquoted[:found]
        before_ok = not prefix.strip(" ")
        if not before_ok:
            j = found - 1
            while j >= 0 and unquoted[j] == " ":
                j -= 1
            before_ok = j >= 0 and unquoted[j] in "{[,-?"
        if before_ok and (after == "" or after == ":" or after.isspace()):
            return True
        pos = after_pos
    for quote in ('"', "'"):
        needle = quote + key + quote
        pos = 0
        while True:
            found = code.find(needle, pos)
            if found == -1:
                break
            after_pos = found + len(needle)
            after = code[after_pos] if after_pos < len(code) else ""
            prefix = code[:found]
            before_ok = not prefix.strip(" ")
            if not before_ok:
                j = found - 1
                while j >= 0 and code[j] == " ":
                    j -= 1
                before_ok = j >= 0 and code[j] in "{[,-?"
            if before_ok and (after == "" or after == ":" or after.isspace()):
                return True
            pos = after_pos
    return False


def read_implicit_policy(data: bytes) -> bool | None:
    """Read only the root policy.allow_implicit_invocation flag.

    This is intentionally a narrow reader for the canonical
    ``agents/openai.yaml`` shape, not a general YAML parser.  It recognizes
    only an unquoted root ``policy:`` mapping, its two-space-indented
    ``allow_implicit_invocation`` literal boolean, and its optional canonical
    ``products`` block list (two- or four-space ``- item`` entries).  Root
    ``interface`` sections, including interface-level invocation flags, are
    ignored.

    Tabs, YAML document markers, anchors or aliases, quoted policy keys or
    values, duplicate root ``policy`` keys, duplicate or malformed policy
    flags, malformed products entries, and nested or ambiguous placement raise
    ``ValueError``.  A missing root ``policy`` or a ``policy`` mapping without
    the flag returns ``None``.
    """
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    if b"\t" in data:
        raise ValueError("tabs are not supported")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("data must be valid UTF-8") from exc
    if text.startswith("\ufeff"):
        raise ValueError("UTF-8 BOM is not supported")
    if "\r" in text:
        text = text.replace("\r\n", "\n")
        if "\r" in text:
            raise ValueError("bare carriage return is not supported")

    flag_key = "allow_implicit_invocation"
    seen_policy = False
    seen_root_keys = set()
    seen_flag = False
    seen_products = False
    in_policy = False
    in_interface = False
    products_open = False
    products_indent = None
    products_items = 0
    result = None

    def finish_products() -> None:
        nonlocal products_open, products_indent, products_items
        if products_open:
            if products_items == 0:
                raise ValueError("policy products list must not be empty")
            products_open = False
            products_indent = None
            products_items = 0

    for line in text.split("\n"):
        if _has_invalid_control(line):
            raise ValueError("invalid control character in metadata source")
        code_parts = []
        unquoted_parts = []
        in_single = False
        in_double = False
        i = 0
        while i < len(line):
            ch = line[i]
            if in_single:
                code_parts.append(ch)
                unquoted_parts.append(" ")
                if ch == "'":
                    if i + 1 < len(line) and line[i + 1] == "'":
                        code_parts.append("'")
                        unquoted_parts.append(" ")
                        i += 2
                        continue
                    in_single = False
            elif in_double:
                code_parts.append(ch)
                unquoted_parts.append(" ")
                if ch == "\\":
                    if i + 1 >= len(line):
                        raise ValueError("dangling escape in quoted scalar")
                    code_parts.append(line[i + 1])
                    unquoted_parts.append(" ")
                    i += 2
                    continue
                if ch == '"':
                    in_double = False
            else:
                if ch == "#" and (i == 0 or line[i - 1].isspace()):
                    break
                if ch in ("'", '"'):
                    j = i - 1
                    while j >= 0 and line[j] == " ":
                        j -= 1
                    prev_nonspace = line[j] if j >= 0 else ""
                    if prev_nonspace in ("", ":", ",", "[", "{", "-"):
                        if ch == "'":
                            in_single = True
                        else:
                            in_double = True
                    code_parts.append(ch)
                    unquoted_parts.append(ch)
                elif ch in ("&", "*"):
                    prev = line[i - 1] if i > 0 else ""
                    nxt = line[i + 1] if i + 1 < len(line) else ""
                    if (prev == "" or prev in " :,[{-") and nxt and not nxt.isspace():
                        raise ValueError("anchors and aliases are not supported")
                    code_parts.append(ch)
                    unquoted_parts.append(ch)
                else:
                    code_parts.append(ch)
                    unquoted_parts.append(ch)
            i += 1
        if in_single or in_double:
            raise ValueError("unterminated quoted scalar")

        code = "".join(code_parts)
        unquoted = "".join(unquoted_parts)
        if not code.strip():
            continue

        indent = len(code) - len(code.lstrip(" "))
        body = code[indent:]

        if indent == 0:
            finish_products()
            root = code.rstrip(" ")
            if (root == "---" or root.startswith("--- ") or
                    root == "..." or root.startswith("... ")):
                raise ValueError("YAML document markers are not supported")
            if root.startswith("{") or root.startswith("["):
                raise ValueError("flow-style root mappings are not supported")
            if root[:1] in ("'", '"', "?", "&", "*", "!", "%", "@", "`"):
                raise ValueError("unsupported root key syntax")
            colon = root.find(":")
            if colon == -1:
                raise ValueError("unsupported root mapping entry")
            root_key = root[:colon]
            if root_key not in ("interface", "policy", "name", "description"):
                raise ValueError("unsupported or ambiguous root key")
            if root_key in seen_root_keys:
                if root_key == "policy":
                    raise ValueError("duplicate root policy")
                raise ValueError("duplicate root key")
            if root_key in ("policy", "interface") and root != root_key + ":":
                if root_key == "policy":
                    raise ValueError("root policy must be exactly 'policy:'")
                raise ValueError("root interface must be exactly 'interface:'")
            if root[colon + 1:].lstrip(" ")[:1] in ("{", "["):
                raise ValueError("flow-style root values are not supported")
            seen_root_keys.add(root_key)
            if root_key == "policy":
                seen_policy = True
                in_policy = True
                in_interface = False
                continue
            if root_key == "interface":
                in_policy = False
                in_interface = True
                continue
            in_policy = False
            in_interface = False
            if _mentions_key(code, unquoted, flag_key):
                raise ValueError(
                    "allow_implicit_invocation is only valid under root policy"
                )
            continue

        if not in_policy:
            if in_interface:
                continue
            if _mentions_key(code, unquoted, flag_key):
                raise ValueError(
                    "allow_implicit_invocation is only valid under root policy"
                )
            continue

        if _mentions_key(code, unquoted, flag_key):
            if indent != 2:
                raise ValueError(
                    "unsupported nested or misindented policy content"
                )
            finish_products()
            if not body.startswith(flag_key + ":"):
                raise ValueError("malformed allow_implicit_invocation field")
            rest = body[len(flag_key) + 1:]
            if not rest.startswith(" "):
                raise ValueError("malformed allow_implicit_invocation field")
            if seen_flag:
                raise ValueError("duplicate allow_implicit_invocation field")
            value = rest.strip(" ")
            if value == "false":
                result = False
            elif value == "true":
                result = True
            else:
                raise ValueError(
                    "allow_implicit_invocation must be literal true or false"
                )
            seen_flag = True
            continue

        if body.startswith("-"):
            if not products_open:
                raise ValueError("unexpected list item in root policy")
            if indent not in (2, 4):
                raise ValueError(
                    "unsupported nested or misindented policy content"
                )
            if products_indent is None:
                products_indent = indent
            elif products_indent != indent:
                raise ValueError("inconsistent policy products indentation")
            if not body.startswith("- "):
                raise ValueError("malformed policy products item")
            item = body[2:].rstrip(" ")
            if item[:1] in ("'", '"') or item[-1:] in ("'", '"'):
                if (len(item) < 2 or item[0] != item[-1] or
                        item[0] not in ("'", '"')):
                    raise ValueError("malformed policy products item")
                item = item[1:-1]
            if (not item or item != item.lstrip(" ") or item.startswith("-") or
                    any(ch.isspace() or
                        ch in "'\"`[]{}:,&*#\\|>!?%" for ch in item)):
                raise ValueError("malformed policy products item")
            products_items += 1
            continue

        if indent != 2:
            raise ValueError("unsupported nested or misindented policy content")
        finish_products()
        if body.rstrip(" ") == "products:":
            if seen_products:
                raise ValueError("duplicate policy products")
            seen_products = True
            products_open = True
            products_indent = None
            products_items = 0
            continue
        raise ValueError("unsupported policy field")

    finish_products()
    if not seen_policy or not seen_flag:
        return None
    return result


def project_skill_bytes(
    data: bytes, policy: bool | None, expected_sha256: str
) -> bytes:
    import hashlib

    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    if policy is not None and type(policy) is not bool:
        raise TypeError("policy must be bool or None")
    if not isinstance(expected_sha256, str):
        raise TypeError("expected_sha256 must be str")
    if (len(expected_sha256) != 64 or
            any(ch not in "0123456789abcdef" for ch in expected_sha256)):
        raise ValueError("expected_sha256 must be lowercase hex SHA-256")
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("SHA-256 mismatch")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("data must be valid UTF-8") from exc

    if data.startswith(b"---\r\n"):
        opening_nl = b"\r\n"
        pos = 5
    elif data.startswith(b"---\n"):
        opening_nl = b"\n"
        pos = 4
    else:
        raise ValueError("missing canonical frontmatter opening delimiter")

    lines = []
    closing_pos = None
    while pos <= len(data):
        lf = data.find(b"\n", pos)
        if lf == -1:
            raw = data[pos:]
            if b"\r" in raw:
                raise ValueError("bare carriage return in frontmatter")
            content = raw
            line_nl = b""
        else:
            raw = data[pos:lf]
            if raw.endswith(b"\r"):
                content = raw[:-1]
                line_nl = b"\r\n"
            else:
                content = raw
                line_nl = b"\n"
            if b"\r" in content:
                raise ValueError("bare carriage return in frontmatter")
        if content == b"---":
            closing_pos = pos
            break
        lines.append((content, line_nl, pos))
        if lf == -1:
            break
        pos = lf + 1
    if closing_pos is None:
        raise ValueError("missing canonical frontmatter closing delimiter")

    seen_name = False
    seen_description = False
    seen_metadata = False
    seen_license = False
    metadata_open = False
    metadata_children = 0
    metadata_last_end = None
    metadata_last_nl = b""
    seen_metadata_keys = set()
    description_block = False
    autoinvoke = None
    seen_autoinvoke = False
    seen_disable = False
    disable_model_invocation = None
    for content, line_nl, line_start in lines:
        try:
            line = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("frontmatter must be valid UTF-8") from exc
        if not line or "\t" in line:
            raise ValueError("malformed frontmatter line")
        if any(ch in line for ch in "\v\f\x1c\x1d\x1e\x85\u2028\u2029"):
            raise ValueError("control line delimiter in frontmatter")
        if _has_invalid_control(line):
            raise ValueError("invalid control character in frontmatter")

        line_end = line_start + len(content) + len(line_nl)

        if line.startswith(" "):
            if description_block:
                if (not line.startswith("  ") or line.startswith("   ") or
                        not line[2:].strip()):
                    raise ValueError(
                        "description block must contain one 2-space indented line"
                    )
                description_block = False
                continue
            if not metadata_open:
                raise ValueError("unexpected indented frontmatter line")
            if not line.startswith("  ") or line.startswith("   "):
                raise ValueError("malformed metadata indentation")
            entry = line[2:]
            if entry == "opencode/autoinvoke: false":
                value = False
            elif entry == "opencode/autoinvoke: true":
                value = True
            elif entry in (
                'version: "3.2"',
                "author: tt-a1i",
                "short-description: Create or update a skill",
            ):
                key = entry.split(":", 1)[0]
                if key in seen_metadata_keys:
                    raise ValueError("duplicate metadata key")
                seen_metadata_keys.add(key)
                metadata_children += 1
                metadata_last_end = line_end
                metadata_last_nl = line_nl
                continue
            else:
                raise ValueError("malformed metadata entry")
            if seen_autoinvoke:
                raise ValueError("duplicate opencode/autoinvoke")
            seen_autoinvoke = True
            autoinvoke = value
            metadata_children += 1
            metadata_last_end = line_end
            metadata_last_nl = line_nl
            continue

        if description_block:
            raise ValueError(
                "description block must contain one 2-space indented line"
            )

        if metadata_open:
            if metadata_children == 0:
                raise ValueError("metadata must contain a supported entry")
            metadata_open = False

        if line.startswith("name:"):
            rest = line[5:]
            name_value = rest[1:] if rest.startswith(" ") else ""
            if (not rest.startswith(" ") or not name_value or
                    name_value.startswith((" ", "\t")) or
                    len(name_value) > 64 or
                    name_value.startswith("-") or
                    name_value.endswith("-") or
                    "--" in name_value or
                    any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-"
                        for ch in name_value)):
                raise ValueError("malformed name field")
            if seen_name:
                raise ValueError("duplicate name")
            seen_name = True
        elif line.startswith("description:"):
            if line == "description: >-":
                if seen_description:
                    raise ValueError("duplicate description")
                seen_description = True
                description_block = True
                continue
            rest = line[12:]
            if (not rest.startswith(" ") or not rest[1:].strip() or
                    rest[1:].startswith((" ", "\t"))):
                raise ValueError("malformed description field")
            value = rest[1:]
            import json
            if value.startswith('"'):
                try:
                    parsed = json.loads(value)
                except (TypeError, ValueError) as exc:
                    raise ValueError("malformed description field") from exc
                if not isinstance(parsed, str) or not parsed.strip():
                    raise ValueError("malformed description field")
            elif value.startswith("'"):
                raise ValueError("malformed description field")
            else:
                import re
                plain = value.rstrip(" ")
                if (value[0].isspace() or
                        value[0] in "{}[]&*!|>%@`#," or
                        (value[0] in "-?:" and
                         (len(value) == 1 or value[1].isspace()))):
                    raise ValueError("malformed description field")
                if (": " in plain or plain.endswith(":") or
                        any(ch == "#" and i > 0 and
                            plain[i - 1].isspace()
                            for i, ch in enumerate(plain))):
                    raise ValueError("malformed description field")
                if plain.casefold() in {
                    "~", "null", "true", "false", "yes", "no", "on",
                    "off", "y", "n", ".nan", ".inf", "+.inf", "-.inf",
                }:
                    raise ValueError("malformed description field")
                try:
                    parsed = json.loads(plain)
                except ValueError:
                    parsed = None
                if parsed is not None and not isinstance(parsed, str):
                    raise ValueError("malformed description field")
                if (re.fullmatch(
                        r"[-+]?(?:0x[0-9a-fA-F_]+|0o?[0-7_]+|"
                        r"0b[01_]+|[0-9][0-9_]*(?::[0-5]?[0-9])+)",
                        plain) or re.fullmatch(
                        r"[-+]?(?:(?:[0-9][0-9_]*)?\.[0-9_]+|"
                        r"[0-9][0-9_]*(?:\.[0-9_]*)?)"
                        r"(?:[eE][-+]?[0-9]+)?",
                        plain) or re.fullmatch(
                        r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
                        r"(?:[Tt ][0-9]{2}:[0-9]{2}(?::[0-9]{2})?"
                        r"(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})?)?",
                        plain)):
                    raise ValueError("malformed description field")
            if seen_description:
                raise ValueError("duplicate description")
            seen_description = True
        elif line == "metadata:":
            if seen_metadata:
                raise ValueError("duplicate metadata")
            seen_metadata = True
            metadata_open = True
            metadata_children = 0
            metadata_last_end = None
            metadata_last_nl = b""
        elif line == "license: Apache-2.0":
            if seen_license:
                raise ValueError("duplicate license")
            seen_license = True
        elif line == "disable-model-invocation: true":
            if seen_disable:
                raise ValueError("duplicate disable-model-invocation")
            seen_disable = True
            disable_model_invocation = True
        elif line == "disable-model-invocation: false":
            if seen_disable:
                raise ValueError("duplicate disable-model-invocation")
            seen_disable = True
            disable_model_invocation = False
        else:
            raise ValueError("unsupported or ambiguous frontmatter field")

    if description_block:
        raise ValueError(
            "description block must contain one 2-space indented line"
        )
    if metadata_open:
        if metadata_children == 0:
            raise ValueError("metadata must contain a supported entry")
        metadata_open = False
    if not seen_name or not seen_description:
        raise ValueError("frontmatter must contain name and description")

    if (seen_autoinvoke and seen_disable and
            (autoinvoke is False) != (disable_model_invocation is True)):
        raise ValueError("conflicting invocation fields")

    if policy is False:
        if ((seen_autoinvoke and autoinvoke is True) or
                (seen_disable and disable_model_invocation is False)):
            raise ValueError("conflicting invocation fields")
        if seen_autoinvoke and autoinvoke is False:
            return data
        if seen_metadata:
            if metadata_last_end is None:
                raise ValueError("metadata must contain a supported entry")
            insert_nl = metadata_last_nl or opening_nl
            insert = b"  opencode/autoinvoke: false" + insert_nl
            return (data[:metadata_last_end] + insert +
                    data[metadata_last_end:])
        insert_nl = lines[-1][1] if lines else opening_nl
        insert = (b"metadata:" + insert_nl +
                  b"  opencode/autoinvoke: false" + insert_nl)
        return data[:closing_pos] + insert + data[closing_pos:]

    if ((seen_autoinvoke and autoinvoke is False) or
            (seen_disable and disable_model_invocation is True)):
        raise ValueError("explicit opt-out conflicts with policy")
    return data
