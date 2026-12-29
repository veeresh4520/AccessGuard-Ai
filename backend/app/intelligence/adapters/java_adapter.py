import re

from tree_sitter import Node, Tree

from app.intelligence.adapters.base import (
    ExtractedCall,
    ExtractedEndpoint,
    ExtractedImport,
    ExtractedInheritance,
    ExtractedSymbol,
    FileExtractionResult,
    LanguageAdapter,
)
from app.intelligence.parser_service import node_span, node_text

_SPRING_MAPPING_METHODS = {
    "GetMapping": "GET",
    "PostMapping": "POST",
    "PutMapping": "PUT",
    "DeleteMapping": "DELETE",
    "PatchMapping": "PATCH",
    "RequestMapping": "ANY",
}

_STRING_LITERAL_RE = re.compile(r'"([^"]*)"')


def _extract_route_arg(annotation_text: str) -> str:
    m = _STRING_LITERAL_RE.search(annotation_text)
    if not m:
        return ""
    return m.group(1)


def _join_routes(prefix: str, path: str) -> str:
    p = (prefix or "").strip()
    s = (path or "").strip()
    if not p and not s:
        return "/"
    combined = f"/{p.strip('/')}/{s.strip('/')}" if p and s else f"/{(p or s).strip('/')}"
    return combined.replace("//", "/") or "/"


def _get_modifiers_and_annotations(node: Node, src: bytes) -> tuple[str | None, list[str], list[str]]:
    visibility = None
    modifiers: list[str] = []
    annotations: list[str] = []
    for child in node.children:
        if child.type == "modifiers":
            for mod in child.children:
                if mod.type in ("marker_annotation", "annotation"):
                    annotations.append(node_text(mod, src))
                else:
                    tok = node_text(mod, src).strip()
                    if tok in ("public", "private", "protected"):
                        visibility = tok
                    if tok:
                        modifiers.append(tok)
    return visibility, modifiers, annotations


def _annotation_name(raw_ann: str) -> str:
    cleaned = raw_ann.lstrip("@").split("(", 1)[0].strip()
    return cleaned.split(".")[-1]


def _extract_params(node: Node, src: bytes) -> list[dict]:
    params: list[dict] = []
    formal = node.child_by_field_name("parameters")
    if formal is None:
        return params
    for child in formal.children:
        if child.type == "formal_parameter":
            ptype = child.child_by_field_name("type")
            pname = child.child_by_field_name("name")
            params.append({
                "name": node_text(pname, src) if pname else "",
                "type": node_text(ptype, src) if ptype else None,
            })
    return params


class JavaAdapter(LanguageAdapter):
    def extract(self, relative_path: str, tree: Tree, source_bytes: bytes) -> FileExtractionResult:
        res = FileExtractionResult()
        root = tree.root_node

        for child in root.children:
            if child.type == "package_declaration":
                raw = node_text(child, source_bytes).removeprefix("package").rstrip(";").strip()
                res.package_name = raw
            elif child.type == "import_declaration":
                raw = node_text(child, source_bytes).removeprefix("import").rstrip(";").strip()
                is_static = raw.startswith("static ")
                if is_static:
                    raw = raw.removeprefix("static ").strip()
                is_wildcard = raw.endswith(".*")
                sp = node_span(child)
                res.imports.append(
                    ExtractedImport(
                        raw_target=raw,
                        is_static=is_static,
                        is_wildcard=is_wildcard,
                        start_line=sp["start_line"],
                        end_line=sp["end_line"],
                    )
                )

        self._walk(root, source_bytes, res, parent_key=None, parent_qname=res.package_name, class_prefix="")
        return res

    def _handle_type_decl(
        self,
        child: Node,
        src: bytes,
        res: FileExtractionResult,
        *,
        parent_key: str | None,
        parent_qname: str | None,
        class_prefix: str,
    ) -> None:
        name_node = child.child_by_field_name("name")
        name = node_text(name_node, src) if name_node else "Anonymous"
        stype = child.type.removesuffix("_declaration")
        vis, mods, anns = _get_modifiers_and_annotations(child, src)
        sp = node_span(child)
        qname = f"{parent_qname}.{name}" if parent_qname else name
        local_key = f"{stype}:{qname}:{sp['start_line']}"

        res.symbols.append(
            ExtractedSymbol(
                local_key=local_key,
                name=name,
                qualified_name=qname,
                symbol_type=stype,
                parent_local_key=parent_key,
                visibility=vis,
                modifiers=mods,
                signature=f"{stype} {name}",
                annotations=anns,
                **sp,
            )
        )

        # Inheritance
        superclass = child.child_by_field_name("superclass")
        if superclass is not None:
            target = node_text(superclass, src).removeprefix("extends").strip()
            res.inheritances.append(
                ExtractedInheritance(local_key, target, "EXTENDS", sp["start_line"], sp["end_line"])
            )
        interfaces = child.child_by_field_name("interfaces")
        if interfaces is not None:
            for type_node in interfaces.named_children:
                if type_node.type == "type_list":
                    for item in type_node.named_children:
                        res.inheritances.append(
                            ExtractedInheritance(local_key, node_text(item, src).strip(), "IMPLEMENTS", sp["start_line"], sp["end_line"])
                        )
                elif type_node.type in ("type_identifier", "generic_type", "scoped_type_identifier"):
                    res.inheritances.append(
                        ExtractedInheritance(local_key, node_text(type_node, src).strip(), "IMPLEMENTS", sp["start_line"], sp["end_line"])
                    )

        # Spring class-level @RequestMapping prefix
        c_prefix = class_prefix
        is_controller = any(_annotation_name(a) in ("RestController", "Controller") for a in anns)
        for a in anns:
            if _annotation_name(a) == "RequestMapping":
                c_prefix = _extract_route_arg(a)

        body = child.child_by_field_name("body")
        if body is not None:
            self._walk_class_body(
                body,
                src,
                res,
                class_key=local_key,
                class_qname=qname,
                class_name=name,
                class_prefix=c_prefix,
                is_controller=is_controller,
            )

    def _walk(
        self,
        node: Node,
        src: bytes,
        res: FileExtractionResult,
        *,
        parent_key: str | None,
        parent_qname: str | None,
        class_prefix: str,
    ) -> None:
        for child in node.children:
            if child.type in ("class_declaration", "interface_declaration", "enum_declaration"):
                self._handle_type_decl(
                    child,
                    src,
                    res,
                    parent_key=parent_key,
                    parent_qname=parent_qname,
                    class_prefix=class_prefix,
                )
            elif child.type == "method_invocation":
                self._record_call(child, src, res, caller_key=parent_key)
                self._walk(child, src, res, parent_key=parent_key, parent_qname=parent_qname, class_prefix=class_prefix)
            else:
                self._walk(child, src, res, parent_key=parent_key, parent_qname=parent_qname, class_prefix=class_prefix)

    def _walk_class_body(
        self,
        body: Node,
        src: bytes,
        res: FileExtractionResult,
        *,
        class_key: str,
        class_qname: str,
        class_name: str,
        class_prefix: str,
        is_controller: bool,
    ) -> None:
        for member in body.children:
            if member.type in ("method_declaration", "constructor_declaration"):
                name_node = member.child_by_field_name("name")
                name = node_text(name_node, src) if name_node else class_name
                stype = "constructor" if member.type == "constructor_declaration" else "method"
                vis, mods, anns = _get_modifiers_and_annotations(member, src)
                params = _extract_params(member, src)
                ret_node = member.child_by_field_name("type")
                ret_type = node_text(ret_node, src) if ret_node else None
                sp = node_span(member)
                param_sig = ", ".join(f"{p['type'] or ''} {p['name']}".strip() for p in params)
                qname = f"{class_qname}.{name}({len(params)})"
                local_key = f"{stype}:{qname}:{sp['start_line']}"

                res.symbols.append(
                    ExtractedSymbol(
                        local_key=local_key,
                        name=name,
                        qualified_name=qname,
                        symbol_type=stype,
                        parent_local_key=class_key,
                        visibility=vis,
                        modifiers=mods,
                        parameters=params,
                        return_type=ret_type,
                        signature=f"{ret_type + ' ' if ret_type else ''}{name}({param_sig})",
                        annotations=anns,
                        **sp,
                    )
                )

                # Constructor dependency injection
                if stype == "constructor":
                    for p in params:
                        if p["type"]:
                            res.injections.append((class_key, p["type"], sp["start_line"]))

                # Spring Boot route annotations
                for a in anns:
                    ann_n = _annotation_name(a)
                    if ann_n in _SPRING_MAPPING_METHODS:
                        method = _SPRING_MAPPING_METHODS[ann_n]
                        sub_path = _extract_route_arg(a)
                        route = _join_routes(class_prefix, sub_path)
                        res.endpoints.append(
                            ExtractedEndpoint(
                                http_method=method,
                                route_pattern=route,
                                framework="Spring Boot",
                                handler_local_key=local_key,
                                handler_name=name,
                                controller_name=class_name,
                                start_line=sp["start_line"],
                                end_line=sp["end_line"],
                                resolution_status="complete" if (is_controller or class_prefix or sub_path) else "partial",
                                evidence=f"Annotation {a} on {class_name}.{name}",
                            )
                        )

                mbody = member.child_by_field_name("body")
                if mbody is not None:
                    self._walk_calls(mbody, src, res, caller_key=local_key)

            elif member.type == "field_declaration":
                vis, mods, anns = _get_modifiers_and_annotations(member, src)
                type_node = member.child_by_field_name("type")
                ftype = node_text(type_node, src) if type_node else None
                sp = node_span(member)
                for decl in member.children:
                    if decl.type == "variable_declarator":
                        n = decl.child_by_field_name("name")
                        if n:
                            fname = node_text(n, src)
                            qname = f"{class_qname}.{fname}"
                            res.symbols.append(
                                ExtractedSymbol(
                                    local_key=f"field:{qname}:{sp['start_line']}",
                                    name=fname,
                                    qualified_name=qname,
                                    symbol_type="field",
                                    parent_local_key=class_key,
                                    visibility=vis,
                                    modifiers=mods,
                                    return_type=ftype,
                                    signature=f"{ftype or ''} {fname}".strip(),
                                    annotations=anns,
                                    **sp,
                                )
                            )
                            if ftype and any(_annotation_name(a) in ("Autowired", "Inject") for a in anns):
                                res.injections.append((class_key, ftype, sp["start_line"]))

            elif member.type in ("class_declaration", "interface_declaration", "enum_declaration"):
                self._handle_type_decl(
                    member,
                    src,
                    res,
                    parent_key=class_key,
                    parent_qname=class_qname,
                    class_prefix=class_prefix,
                )

    def _walk_calls(self, node: Node, src: bytes, res: FileExtractionResult, caller_key: str) -> None:
        stack = [node]
        while stack:
            curr = stack.pop()
            if curr.type == "method_invocation":
                self._record_call(curr, src, res, caller_key=caller_key)
            for ch in reversed(curr.children):
                stack.append(ch)

    def _record_call(self, node: Node, src: bytes, res: FileExtractionResult, caller_key: str | None) -> None:
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        called_name = node_text(name_node, src)
        obj_node = node.child_by_field_name("object")
        receiver = node_text(obj_node, src) if obj_node is not None else None
        args_node = node.child_by_field_name("arguments")
        arg_count = sum(1 for c in args_node.named_children) if args_node is not None else 0
        sp = node_span(node)
        res.calls.append(
            ExtractedCall(
                caller_local_key=caller_key,
                called_name=called_name,
                receiver=receiver,
                arg_count=arg_count,
                start_line=sp["start_line"],
                end_line=sp["end_line"],
            )
        )
