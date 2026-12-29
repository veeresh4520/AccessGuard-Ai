import re
from pathlib import PurePosixPath

from tree_sitter import Node, Tree

from app.intelligence.adapters.base import (
    ExtractedCall,
    ExtractedEndpoint,
    ExtractedImport,
    ExtractedInheritance,
    ExtractedJsxUsage,
    ExtractedSymbol,
    FileExtractionResult,
    LanguageAdapter,
)
from app.intelligence.parser_service import node_span, node_text

_EXPRESS_METHODS = {"get", "post", "put", "delete", "patch", "use"}
_HTTP_METHODS = {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}
_QUOTED_RE = re.compile(r"""^['"`]([^'"`]*)['"`]$""")


def _strip_quotes(raw: str) -> str:
    m = _QUOTED_RE.match(raw.strip())
    return m.group(1) if m else raw.strip()


def _extract_js_params(func_node: Node, src: bytes) -> list[dict]:
    params: list[dict] = []
    pnode = func_node.child_by_field_name("parameters")
    if pnode is None:
        return params
    for child in pnode.named_children:
        raw = node_text(child, src).strip()
        if not raw:
            continue
        name = raw.split(":", 1)[0].split("=", 1)[0].strip()
        ptype = raw.split(":", 1)[1].split("=", 1)[0].strip() if ":" in raw else None
        params.append({"name": name, "type": ptype})
    return params


def _is_react_component_name(name: str) -> bool:
    return bool(name) and name[0].isupper() and any(c.islower() for c in name)


def _nextjs_route_from_path(relative_path: str) -> str | None:
    parts = PurePosixPath(relative_path).parts
    if "app" not in parts:
        return None
    idx = parts.index("app")
    sub = list(parts[idx + 1:-1])
    # Filter route groups like (marketing)
    cleaned = [p for p in sub if not (p.startswith("(") and p.endswith(")"))]
    return "/" + "/".join(cleaned) if cleaned else "/"


class JsTsAdapter(LanguageAdapter):
    def extract(self, relative_path: str, tree: Tree, source_bytes: bytes) -> FileExtractionResult:
        res = FileExtractionResult()
        root = tree.root_node
        filename = PurePosixPath(relative_path).name.lower()
        is_next_route_file = filename in ("route.ts", "route.js")
        next_route_pattern = _nextjs_route_from_path(relative_path)

        self._walk(
            root,
            source_bytes,
            res,
            relative_path=relative_path,
            parent_key=None,
            parent_qname=PurePosixPath(relative_path).stem,
            is_next_route_file=is_next_route_file,
            next_route_pattern=next_route_pattern,
        )
        return res

    def _walk(
        self,
        node: Node,
        src: bytes,
        res: FileExtractionResult,
        *,
        relative_path: str,
        parent_key: str | None,
        parent_qname: str,
        is_next_route_file: bool,
        next_route_pattern: str | None,
    ) -> None:
        for child in node.children:
            ctype = child.type

            if ctype == "import_statement":
                source_node = child.child_by_field_name("source")
                raw_target = _strip_quotes(node_text(source_node, src)) if source_node else ""
                sp = node_span(child)
                if raw_target:
                    res.imports.append(
                        ExtractedImport(
                            raw_target=raw_target,
                            start_line=sp["start_line"],
                            end_line=sp["end_line"],
                        )
                    )
                continue

            if ctype == "export_statement":
                raw = node_text(child, src)
                source_node = child.child_by_field_name("source")
                if source_node:
                    sp = node_span(child)
                    res.imports.append(
                        ExtractedImport(
                            raw_target=_strip_quotes(node_text(source_node, src)),
                            start_line=sp["start_line"],
                            end_line=sp["end_line"],
                        )
                    )
                res.exports.append(raw.split("\n", 1)[0][:120])
                self._walk(
                    child,
                    src,
                    res,
                    relative_path=relative_path,
                    parent_key=parent_key,
                    parent_qname=parent_qname,
                    is_next_route_file=is_next_route_file,
                    next_route_pattern=next_route_pattern,
                )
                continue

            if ctype in ("class_declaration", "interface_declaration", "enum_declaration"):
                name_node = child.child_by_field_name("name")
                name = node_text(name_node, src) if name_node else "Anonymous"
                stype = ctype.removesuffix("_declaration")
                sp = node_span(child)
                qname = f"{parent_qname}.{name}"
                local_key = f"{stype}:{qname}:{sp['start_line']}"
                res.symbols.append(
                    ExtractedSymbol(
                        local_key=local_key,
                        name=name,
                        qualified_name=qname,
                        symbol_type=stype,
                        parent_local_key=parent_key,
                        signature=f"{stype} {name}",
                        **sp,
                    )
                )
                # Heritage (extends/implements)
                for sub in child.children:
                    if sub.type == "class_heritage":
                        raw_h = node_text(sub, src)
                        if "extends" in raw_h:
                            target = raw_h.split("extends", 1)[1].split("implements", 1)[0].strip()
                            if target:
                                res.inheritances.append(
                                    ExtractedInheritance(local_key, target, "EXTENDS", sp["start_line"], sp["end_line"])
                                )
                        if "implements" in raw_h:
                            raw_impl = raw_h.split("implements", 1)[1].strip()
                            for iface in [x.strip() for x in raw_impl.split(",") if x.strip()]:
                                res.inheritances.append(
                                    ExtractedInheritance(local_key, iface, "IMPLEMENTS", sp["start_line"], sp["end_line"])
                                )

                body = child.child_by_field_name("body")
                if body:
                    self._walk(
                        body,
                        src,
                        res,
                        relative_path=relative_path,
                        parent_key=local_key,
                        parent_qname=qname,
                        is_next_route_file=False,
                        next_route_pattern=None,
                    )
                continue

            if ctype in ("function_declaration", "method_definition"):
                name_node = child.child_by_field_name("name")
                name = node_text(name_node, src) if name_node else "anonymous"
                params = _extract_js_params(child, src)
                ret_node = child.child_by_field_name("return_type")
                ret_type = node_text(ret_node, src).lstrip(":").strip() if ret_node else None
                sp = node_span(child)
                is_method = ctype == "method_definition"
                stype = (
                    "method"
                    if is_method
                    else ("react_component" if _is_react_component_name(name) and relative_path.endswith((".tsx", ".jsx")) else "function")
                )
                qname = f"{parent_qname}.{name}"
                local_key = f"{stype}:{qname}:{sp['start_line']}"
                psig = ", ".join(p["name"] for p in params)

                res.symbols.append(
                    ExtractedSymbol(
                        local_key=local_key,
                        name=name,
                        qualified_name=qname,
                        symbol_type=stype,
                        parent_local_key=parent_key,
                        parameters=params,
                        return_type=ret_type,
                        signature=f"{name}({psig})",
                        **sp,
                    )
                )

                # Next.js App Router HTTP handler export (GET/POST/PUT/DELETE/PATCH)
                if is_next_route_file and next_route_pattern and name in _HTTP_METHODS:
                    res.endpoints.append(
                        ExtractedEndpoint(
                            http_method=name,
                            route_pattern=next_route_pattern,
                            framework="Next.js",
                            handler_local_key=local_key,
                            handler_name=name,
                            controller_name=PurePosixPath(relative_path).name,
                            start_line=sp["start_line"],
                            end_line=sp["end_line"],
                            resolution_status="complete",
                            evidence=f"Next.js App Router export {name}() in {relative_path}",
                        )
                    )

                body = child.child_by_field_name("body")
                if body:
                    self._walk(
                        body,
                        src,
                        res,
                        relative_path=relative_path,
                        parent_key=local_key,
                        parent_qname=qname,
                        is_next_route_file=False,
                        next_route_pattern=None,
                    )
                continue

            if ctype == "variable_declarator":
                name_node = child.child_by_field_name("name")
                val_node = child.child_by_field_name("value")
                if name_node and val_node and val_node.type in ("arrow_function", "function_expression"):
                    name = node_text(name_node, src)
                    params = _extract_js_params(val_node, src)
                    sp = node_span(child)
                    stype = (
                        "react_component"
                        if _is_react_component_name(name) and relative_path.endswith((".tsx", ".jsx"))
                        else "function"
                    )
                    qname = f"{parent_qname}.{name}"
                    local_key = f"{stype}:{qname}:{sp['start_line']}"
                    res.symbols.append(
                        ExtractedSymbol(
                            local_key=local_key,
                            name=name,
                            qualified_name=qname,
                            symbol_type=stype,
                            parent_local_key=parent_key,
                            parameters=params,
                            signature=f"{name}({', '.join(p['name'] for p in params)})",
                            **sp,
                        )
                    )
                    if is_next_route_file and next_route_pattern and name in _HTTP_METHODS and parent_key is None:
                        res.endpoints.append(
                            ExtractedEndpoint(
                                http_method=name,
                                route_pattern=next_route_pattern,
                                framework="Next.js",
                                handler_local_key=local_key,
                                handler_name=name,
                                controller_name=PurePosixPath(relative_path).name,
                                start_line=sp["start_line"],
                                end_line=sp["end_line"],
                                resolution_status="complete",
                                evidence=f"Next.js App Router export const {name} in {relative_path}",
                            )
                        )
                    body = val_node.child_by_field_name("body")
                    if body:
                        self._walk(
                            body,
                            src,
                            res,
                            relative_path=relative_path,
                            parent_key=local_key,
                            parent_qname=qname,
                            is_next_route_file=False,
                            next_route_pattern=None,
                        )
                    continue

            if ctype == "call_expression":
                self._handle_call(child, src, res, caller_key=parent_key, relative_path=relative_path)

            if ctype in ("jsx_opening_element", "jsx_self_closing_element"):
                n = child.child_by_field_name("name")
                if n:
                    comp = node_text(n, src)
                    if _is_react_component_name(comp):
                        sp = node_span(child)
                        res.jsx_usages.append(
                            ExtractedJsxUsage(parent_key, comp, sp["start_line"], sp["end_line"])
                        )

            self._walk(
                child,
                src,
                res,
                relative_path=relative_path,
                parent_key=parent_key,
                parent_qname=parent_qname,
                is_next_route_file=is_next_route_file,
                next_route_pattern=next_route_pattern,
            )

    def _handle_call(
        self,
        node: Node,
        src: bytes,
        res: FileExtractionResult,
        *,
        caller_key: str | None,
        relative_path: str,
    ) -> None:
        func = node.child_by_field_name("function")
        args = node.child_by_field_name("arguments")
        if func is None:
            return
        arg_nodes = list(args.named_children) if args is not None else []
        sp = node_span(node)

        # CommonJS require()
        if func.type == "identifier" and node_text(func, src) == "require" and arg_nodes:
            target = _strip_quotes(node_text(arg_nodes[0], src))
            if target:
                res.imports.append(
                    ExtractedImport(raw_target=target, start_line=sp["start_line"], end_line=sp["end_line"])
                )
            return

        receiver = None
        called_name = ""
        if func.type == "member_expression":
            obj = func.child_by_field_name("object")
            prop = func.child_by_field_name("property")
            receiver = node_text(obj, src) if obj else None
            called_name = node_text(prop, src) if prop else ""
        else:
            called_name = node_text(func, src)

        if called_name:
            res.calls.append(
                ExtractedCall(
                    caller_local_key=caller_key,
                    called_name=called_name,
                    receiver=receiver,
                    arg_count=len(arg_nodes),
                    start_line=sp["start_line"],
                    end_line=sp["end_line"],
                )
            )

        # Express.js route detection: app.get('/path', handler) / router.post('/path', mw, handler)
        if receiver and receiver.lower() in ("app", "router") and called_name in _EXPRESS_METHODS and arg_nodes:
            first_arg = node_text(arg_nodes[0], src)
            route_path = _strip_quotes(first_arg)
            if route_path.startswith("/"):
                mw = [node_text(a, src)[:80] for a in arg_nodes[1:-1] if a.type in ("identifier", "member_expression")]
                handler_name = node_text(arg_nodes[-1], src)[:80] if len(arg_nodes) >= 2 and arg_nodes[-1].type == "identifier" else None
                res.endpoints.append(
                    ExtractedEndpoint(
                        http_method="USE" if called_name == "use" else called_name.upper(),
                        route_pattern=route_path,
                        framework="Express.js",
                        handler_local_key=None,
                        handler_name=handler_name,
                        controller_name=receiver,
                        middleware_refs=mw,
                        start_line=sp["start_line"],
                        end_line=sp["end_line"],
                        resolution_status="complete" if handler_name else "partial",
                        evidence=f"Express {receiver}.{called_name}('{route_path}') in {relative_path}",
                    )
                )
