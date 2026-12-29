import networkx as nx

from app.intelligence.adapters.java_adapter import JavaAdapter
from app.intelligence.adapters.js_ts_adapter import JsTsAdapter
from app.intelligence.graph_engine import (
    bounded_bfs_neighbors,
    bounded_shortest_path,
    detect_bounded_cycles,
)
from app.intelligence.parser_service import parse_source_bytes
from app.intelligence.resolver import resolve_js_import


def test_java_spring_boot_extraction_and_crlf():
    java_src = (
        "package com.demo;\r\n"
        "import com.demo.StudentService;\r\n"
        "@RestController\r\n"
        '@RequestMapping("/api/students")\r\n'
        "public class StudentController {\r\n"
        "    private final StudentService studentService;\r\n"
        "    public StudentController(StudentService studentService) {\r\n"
        "        this.studentService = studentService;\r\n"
        "    }\r\n"
        '    @GetMapping("/{id}")\r\n'
        "    public String getStudent(String id) {\r\n"
        "        return studentService.findStudent(id);\r\n"
        "    }\r\n"
        "}\r\n"
    ).encode("utf-8")

    parsed = parse_source_bytes("src/StudentController.java", java_src)
    assert parsed.status == "parsed"
    assert parsed.tree is not None

    ext = JavaAdapter().extract("src/StudentController.java", parsed.tree, java_src)
    assert ext.package_name == "com.demo"
    assert any(i.raw_target == "com.demo.StudentService" for i in ext.imports)

    sym_names = {s.name for s in ext.symbols}
    assert {"StudentController", "studentService", "getStudent"}.issubset(sym_names)

    # Exact byte slice verification (Tree-sitter class_declaration includes class annotations)
    cls = next(s for s in ext.symbols if s.name == "StudentController" and s.symbol_type == "class")
    cls_text = java_src[cls.start_byte:cls.end_byte].decode("utf-8")
    assert cls_text.startswith("@RestController")
    assert "public class StudentController" in cls_text
    assert cls.start_line == 3

    # Spring endpoint prefix + method path combined
    assert len(ext.endpoints) == 1
    ep = ext.endpoints[0]
    assert ep.http_method == "GET"
    assert ep.route_pattern == "/api/students/{id}"
    assert ep.framework == "Spring Boot"

    # Constructor injection & method call detected
    assert any(dep == "StudentService" for _, dep, _ in ext.injections)
    assert any(c.called_name == "findStudent" and c.receiver == "studentService" for c in ext.calls)


def test_js_ts_express_react_and_nextjs_extraction():
    express_src = b"""
import express from 'express';
const helper = require('./helper');
const router = express.Router();
router.get('/items', authMiddleware, listItems);
function listItems(req, res) { return helper.run(); }
"""
    p1 = parse_source_bytes("src/routes.js", express_src)
    assert p1.status == "parsed" and p1.tree is not None
    ext1 = JsTsAdapter().extract("src/routes.js", p1.tree, express_src)
    assert any(i.raw_target == "express" for i in ext1.imports)
    assert any(i.raw_target == "./helper" for i in ext1.imports)
    assert any(e.framework == "Express.js" and e.http_method == "GET" and e.route_pattern == "/items" for e in ext1.endpoints)

    tsx_src = b"""
import { Button } from '@/components/Button';
export function ProfileCard() {
  return <Button label="Save" />;
}
"""
    p2 = parse_source_bytes("src/ProfileCard.tsx", tsx_src)
    assert p2.status == "parsed" and p2.tree is not None
    ext2 = JsTsAdapter().extract("src/ProfileCard.tsx", p2.tree, tsx_src)
    assert any(s.symbol_type == "react_component" and s.name == "ProfileCard" for s in ext2.symbols)
    assert any(u.component_name == "Button" for u in ext2.jsx_usages)

    next_route = b"export async function GET() { return new Response('ok'); }\n"
    p3 = parse_source_bytes("src/app/api/orders/route.ts", next_route)
    assert p3.status == "parsed" and p3.tree is not None
    ext3 = JsTsAdapter().extract("src/app/api/orders/route.ts", p3.tree, next_route)
    assert any(e.framework == "Next.js" and e.http_method == "GET" and e.route_pattern == "/api/orders" for e in ext3.endpoints)


def test_syntax_error_recovery_and_unsupported_language():
    broken = b"public class Broken { public void run( { }"
    res = parse_source_bytes("Broken.java", broken)
    assert res.status == "parsed_with_errors"
    assert res.syntax_error_count >= 1
    assert len(res.diagnostics) >= 1

    unsupported = parse_source_bytes("notes.md", b"# Hello")
    assert unsupported.status == "unsupported"


def test_import_resolution_and_graph_algorithms():
    paths = {"src/index.ts", "src/utils/math.ts", "src/components/Button.tsx"}
    assert resolve_js_import("./utils/math", "src/index.ts", paths) == ("src/utils/math.ts", "resolved")
    assert resolve_js_import("@/components/Button", "src/index.ts", paths) == ("src/components/Button.tsx", "resolved")
    assert resolve_js_import("react", "src/index.ts", paths) == (None, "external")
    assert resolve_js_import("node:crypto", "src/index.ts", paths) == (None, "stdlib")
    assert resolve_js_import("./missing", "src/index.ts", paths) == (None, "unresolved")

    g = nx.MultiDiGraph()
    g.add_edge("A", "B")
    g.add_edge("B", "C")
    g.add_edge("C", "A")
    assert bounded_shortest_path(g, "A", "C", max_depth=3) == ["A", "B", "C"]
    neighbors = bounded_bfs_neighbors(g, "A", direction="outgoing", max_depth=2)
    assert {n["node_id"] for n in neighbors} == {"B", "C"}
    assert len(detect_bounded_cycles(g)) >= 1
