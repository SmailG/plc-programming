"""Minimal namespace-aware XML tree with line numbers (expat, stdlib only).

ElementTree drops line numbers, and a finding without a line is half as useful.
External entities and DTDs are never fetched, and entity declarations are refused. Because
entity declarations precede the root element, the format sniffer stops at the first one too:
a file that declares an entity is not detected as any format, so the edit-time hook skips it,
and validating it with an explicit format reports XML001.
"""

from __future__ import annotations

import re
import xml.parsers.expat
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(eq=False)
class Node:
    tag: str  # local name
    ns: str  # namespace URI, "" when none
    attrib: dict[str, str]
    line: int
    parent: "Node | None" = None
    children: list["Node"] = field(default_factory=list)
    text: str = ""
    text_line: int = 0  # line where the first character data chunk started

    def find(self, tag: str) -> "Node | None":
        return next((c for c in self.children if c.tag == tag), None)

    def findall(self, tag: str) -> list["Node"]:
        return [c for c in self.children if c.tag == tag]

    def iter(self, tag: str | None = None):
        stack = [self]
        while stack:
            node = stack.pop()
            if tag is None or node.tag == tag:
                yield node
            stack.extend(reversed(node.children))

    def ancestor(self, tag: str) -> "Node | None":
        p = self.parent
        while p is not None and p.tag != tag:
            p = p.parent
        return p

    def get(self, name: str, default: str | None = None) -> str | None:
        if name in self.attrib:
            return self.attrib[name]
        # namespaced attributes arrive as "uri}local"; match on the local part
        for key, value in self.attrib.items():
            if key.rsplit("}", 1)[-1] == name:
                return value
        return default

    def all_text(self) -> str:
        return self.text + "".join(c.all_text() for c in self.children)


class _EntityDeclared(Exception):
    """Raised inside sniff_root's parser at the first entity declaration."""


class XmlError(Exception):
    def __init__(self, message: str, line: int | None):
        super().__init__(message)
        self.line = line


# Expat reads UTF-8, UTF-16 and single-byte encodings. Chinese, Japanese and Korean tools also write these.
_CJK = re.compile(rb"""\s*<\?xml[^>]{0,80}?\bencoding\s*=\s*["'](gb2312|gbk|gb18030|big5|shift_jis|euc-jp|euc-kr)["']""", re.I)


# Files often declare the older name but hold characters of its superset, which the strict codec would lose.
_SUPERSET = {"gb2312": "gb18030", "gbk": "gb18030", "shift_jis": "cp932", "euc-kr": "cp949"}


def _expat_input(data: bytes) -> tuple[bytes, str | None]:
    """The data and the encoding to give expat; None leaves it to the XML declaration."""
    match = _CJK.match(data)
    if match is None:
        return data, None
    name = match.group(1).decode("ascii").lower()
    return data.decode(_SUPERSET.get(name, name), errors="replace").encode("utf-8"), "utf-8"


def parse_bytes(data: bytes) -> Node:
    data, encoding = _expat_input(data)
    parser = xml.parsers.expat.ParserCreate(encoding, namespace_separator="}")
    parser.SetParamEntityParsing(xml.parsers.expat.XML_PARAM_ENTITY_PARSING_NEVER)
    root: list[Node] = []
    stack: list[Node] = []
    chunks: list[list[str]] = []  # character data of each open element, joined once at its end

    def split(name: str) -> tuple[str, str]:
        if "}" in name:
            ns, local = name.rsplit("}", 1)
            return ns, local
        return "", name

    def start(name, attrs):
        ns, local = split(name)
        node = Node(local, ns, dict(attrs), parser.CurrentLineNumber, stack[-1] if stack else None)
        if stack:
            stack[-1].children.append(node)
        else:
            root.append(node)
        stack.append(node)
        chunks.append([])

    def end(_name):
        node = stack.pop()
        node.text = "".join(chunks.pop())

    def chars(data):
        if stack:
            if not chunks[-1]:
                stack[-1].text_line = parser.CurrentLineNumber
            chunks[-1].append(data)

    def entity_decl(*_args):
        # Expanding entities makes the work grow with the nesting, not the file size.
        raise XmlError("XML entity declarations are not supported", parser.CurrentLineNumber)

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    parser.EntityDeclHandler = entity_decl
    try:
        parser.Parse(data, True)
    except xml.parsers.expat.ExpatError as exc:
        raise XmlError(f"XML is not well-formed: {xml.parsers.expat.ErrorString(exc.code)}", exc.lineno) from exc
    except (ValueError, LookupError) as exc:  # expat reads only single-byte encodings and UTF-8/16
        raise XmlError(f"the XML declares an encoding this check cannot read: {exc}", None) from exc
    if not root:
        raise XmlError("empty document", None)
    return root[0]


def parse_file(path: Path) -> Node:
    return parse_bytes(path.read_bytes())


def sniff_root(path: Path) -> tuple[str, str] | None:
    """(namespace, local name) of the root element, or None if it is not XML.

    A document that declares an entity gives ("", ""), which matches no format: the declaration
    comes before the root, so the parser stops before any entity is expanded (a root attribute
    or an ATTLIST default could otherwise expand to megabytes). None would read as broken XML,
    and the hook would then block edits to ordinary non-PLC .xml files that declare entities.
    """
    try:
        head = path.read_bytes()[:65536]  # a long licence comment can precede the root
    except OSError:
        return None
    stripped = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if not stripped.startswith((b"<", b"\xff\xfe<\0", b"\xfe\xff\0<")):  # the last two: UTF-16 with its byte order mark
        return None
    head, encoding = _expat_input(head)
    parser = xml.parsers.expat.ParserCreate(encoding, namespace_separator="}")
    found: list[str] = []

    def start(name, _attrs):
        found.append(name)
        raise StopIteration

    def entity_decl(*_args):
        raise _EntityDeclared

    parser.StartElementHandler = start
    parser.EntityDeclHandler = entity_decl
    try:
        parser.Parse(head, False)
    except StopIteration:
        pass
    except (_EntityDeclared, ValueError, LookupError):  # or an encoding nothing here reads
        return "", ""
    except xml.parsers.expat.ExpatError:
        return None
    if not found:
        return None
    name = found[0]
    if "}" in name:
        ns, local = name.rsplit("}", 1)
        return ns, local
    return "", name
