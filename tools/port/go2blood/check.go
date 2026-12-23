package main

// The checker's data model (src/check/types.blood): types, signatures and friends are handles read through accessors on
// `Checker`, links are rows, stored slices are pooled `List`s, names are atoms, and caches are keyed by handles.

import (
	"fmt"
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"sort"
	"strings"
)

// checkMode is on for the checker package.
var checkMode bool

// recPrefix gives the accessor prefix of each record's fields.
var recPrefix = map[string]string{
	"Type": "type", "TypeBase": "type", "IntrinsicType": "intrinsic", "LiteralType": "literal", "UniqueESSymbolType": "unique_es_symbol",
	"ConstrainedType": "type", "StructuredType": "structured", "structuredTypeExtra": "structured", "ObjectType": "object",
	"TypeReference": "object", "InterfaceType": "interface", "TupleType": "tuple", "InstantiationExpressionType": "object",
	"MappedType": "mapped", "ReverseMappedType": "reverse_mapped", "EvolvingArrayType": "evolving_array",
	"UnionOrIntersectionType": "union", "UnionType": "union", "IntersectionType": "union", "TypeParameter": "type_parameter",
	"IndexType": "index", "IndexedAccessType": "indexed_access", "TemplateLiteralType": "template_literal",
	"StringMappingType": "string_mapping", "SubstitutionType": "substitution", "ConditionalType": "conditional",
	"Signature": "signature", "signatureExtra": "signature", "CompositeSignature": "signature_composite", "TypePredicate": "predicate",
	"IndexInfo": "index_info", "TypeAlias": "alias", "ConditionalRoot": "root", "LazyState": "lazy", "MemberLayout": "layout",
	"InferenceInfo": "inference", "InferenceContext": "context",
}

var typeStructs = map[string]bool{"Type": true, "TypeBase": true, "IntrinsicType": true, "LiteralType": true, "UniqueESSymbolType": true, "ConstrainedType": true, "StructuredType": true, "structuredTypeExtra": true, "ObjectType": true, "TypeReference": true, "InterfaceType": true, "TupleType": true, "InstantiationExpressionType": true, "MappedType": true, "ReverseMappedType": true, "EvolvingArrayType": true, "UnionOrIntersectionType": true, "UnionType": true, "IntersectionType": true, "TypeParameter": true, "IndexType": true, "IndexedAccessType": true, "TemplateLiteralType": true, "StringMappingType": true, "SubstitutionType": true, "ConditionalType": true}

// linkStores maps a links record to its store on Checker.
var linkStores = map[string]string{
	"NodeLinks": "node_links", "SignatureLinks": "signature_links", "SymbolNodeLinks": "symbol_node_links", "TypeNodeLinks": "type_node_links",
	"EnumMemberLinks": "enum_member_links", "AssertionLinks": "assertion_links", "ArrayLiteralLinks": "array_literal_links",
	"SwitchStatementLinks": "switch_statement_links", "ComputedNameNodeLinks": "computed_name_links",
	"SymbolReferenceLinks": "symbol_reference_links", "ValueSymbolLinks": "value_symbol_links", "valueSymbolExtra": "value_symbol_links",
	"MappedSymbolLinks": "mapped_symbol_links", "DeferredSymbolLinks": "deferred_symbol_links", "AliasSymbolLinks": "alias_symbol_links",
	"ModuleSymbolLinks": "module_symbol_links", "LateBoundLinks": "late_bound_links", "ExportTypeLinks": "export_type_links",
	"MembersAndExportsLinks": "members_and_exports_links", "TypeAliasLinks": "type_alias_links", "DeclaredTypeLinks": "declared_type_links",
	"SpreadLinks": "spread_links", "VarianceLinks": "variance_links", "ReverseMappedSymbolLinks": "reverse_mapped_symbol_links",
	"MarkedAssignmentSymbolLinks": "marked_assignment_symbol_links", "SourceFileLinks": "source_file_links",
	"JsxElementLinks": "jsx_element_links", "ContainingSymbolLinks": "symbol_container_links",
}

// pagedLinks have one field, kept in a map from the handle; a "row" is the handle itself.
var pagedLinks = map[string]string{"SymbolNodeLinks": "Symbol", "AssertionLinks": "Type", "SymbolReferenceLinks": "", "LateBoundLinks": "Symbol"}

var knownAtoms = map[string]string{}

// unsignedConstants has the reference's integer types whose constants src/check/flags_gen.blood declares as u32.
var unsignedConstants = map[string]bool{}

// srcFns has the functions that src defines, as `name` or `Type.name`.
var srcFns = map[string]bool{}

// sequence writes the calls to `core` and `slices` that take a slice of nodes or handles.
// The helpers are in src/check/seq.blood: `_nodes` ones take a `NodeList`, the plain ones a `List`.
func (g *gen) sequence(pkg, name string, c *ast.CallExpr, as []string) string {
	if pkg != "core" && pkg != "slices" || len(c.Args) == 0 {
		return ""
	}
	rep := ""
	x := g.expr(c.Args[0])
	if l, ok := g.unNodes(x); ok {
		rep, x = "nodes", l
	} else if pooled(info.TypeOf(c.Args[0])) {
		rep = g.rep(c.Args[0], x)
	}
	if rep == "" || rep == "vec" {
		return ""
	}
	suffix := ""
	if rep == "nodes" {
		suffix = "_nodes"
	}
	if len(c.Args) == 2 && len(as) == 2 {
		f := as[1]
		if f == "Checker."+strings.TrimPrefix(f, "Checker.") {
			f = "{ mut c, x => c." + strings.TrimPrefix(f, "Checker.") + "(x) }"
		} else {
			f = regexp.MustCompile(`^\{ (\w+) =>`).ReplaceAllString(f, "{ mut c, $1 =>")
		}
		h := map[string]string{"Some": "some", "Every": "every", "Find": "find", "Filter": "filter", "Map": "map", "SameMap": "map", "FindIndex": "find_index", "IndexFunc": "find_index", "ContainsFunc": "some", "MapNonNil": "map_some"}[name]
		if h != "" {
			if rep == "list" {
				f = regexp.MustCompile(`^\{ mut c, (\w+) =>`).ReplaceAllString(f, "{ mut c, move $1 =>")
			}
			return "c." + h + "_in" + suffix + "(" + x + ", " + f + ")"
		}
		switch name {
		case "Index":
			if rep == "nodes" {
				return "c.index_in_nodes(" + x + ", " + as[1] + ")"
			}
			return "c.index_of(" + x + ", " + as[1] + ")"
		case "Contains":
			if rep == "nodes" {
				return "(c.index_in_nodes(" + x + ", " + as[1] + ") >= 0)"
			}
			return "c.contains(" + x + ", " + as[1] + ")"
		case "Concatenate":
			if rep == "list" {
				return "c.concat(" + x + ", " + g.asList(c.Args[1]) + ")"
			}
		case "AppendIfUnique":
			if rep == "list" {
				return "(if c.contains(" + x + ", " + as[1] + ") { " + x + " } else { c.append(" + x + ", " + as[1] + ") })"
			}
		}
	}
	if len(c.Args) == 1 && (name == "FirstOrNil" || name == "LastOrNil") {
		f := strings.ToLower(strings.TrimSuffix(name, "OrNil"))
		if rep == "nodes" {
			return g.at() + "." + f + "(" + x + ")"
		}
		return "c." + f + "(" + x + ")"
	}
	return ""
}

// eachChild writes the statement `node.ForEachChild(c.f)` as a cursor loop, because `f` needs the checker.
func (g *gen) eachChild(e ast.Expr) string {
	c, ok := ast.Unparen(e).(*ast.CallExpr)
	if !ok || !checkMode || len(c.Args) != 1 {
		return ""
	}
	s, ok := c.Fun.(*ast.SelectorExpr)
	if !ok || s.Sel.Name != "ForEachChild" || cls(info.TypeOf(s.X)) != cNode {
		return ""
	}
	f := g.expr(c.Args[0])
	if !strings.HasPrefix(f, "Checker.") {
		return ""
	}
	g.tmp++
	it, n := fmt.Sprintf("it%d", g.tmp), fmt.Sprintf("child%d", g.tmp)
	stop := ""
	if t, ok := info.TypeOf(c.Args[0]).Underlying().(*types.Signature); ok && t.Results().Len() == 1 {
		stop = "    if c." + strings.TrimPrefix(f, "Checker.") + "(" + n + ") { break }"
	} else {
		stop = "    c." + strings.TrimPrefix(f, "Checker.") + "(" + n + ")"
	}
	return "let " + it + " = c.a.child_cursor(" + g.expr(s.X) + ")\nloop {\n    let " + n + " = c.a.next_child(mut " + it + ")\n    if " + n + ".nil() { break }\n" + stop + "\n}"
}

func setupCheck(root string) {
	filepath.Walk(filepath.Join(root, "src"), func(p string, _ os.FileInfo, err error) error {
		if err == nil && strings.HasSuffix(p, ".blood") && filepath.Base(p) != "stubs_gen.blood" {
			b, _ := os.ReadFile(p)
			for _, m := range regexp.MustCompile(`(?m)^(?:pub )?(?:inline )?fn ([\w.]+)`).FindAllStringSubmatch(string(b), -1) {
				srcFns[m[1]] = true
			}
		}
		return nil
	})
	flags, _ := os.ReadFile(filepath.Join(root, "src/check/flags_gen.blood"))
	for _, m := range regexp.MustCompile(`(?m)^// \w+: (\w+)\npub const \w+: u32`).FindAllStringSubmatch(string(flags), -1) {
		unsignedConstants[m[1]] = true
	}
	for n := range recPrefix {
		if typeStructs[n] {
			handles[n] = "NIL_TYPE"
			typeNames[n] = "Type"
		}
	}
	for n, nil_ := range map[string]string{"LazyState": "LazyState { i: 0 }", "MemberLayout": "MemberLayout { i: 0 }", "ConditionalRoot": "ConditionalRoot { i: 0 }", "InferenceInfo": "InferenceInfo { i: 0 }", "Diagnostic": "NIL_DIAG", "SymbolMap": "NIL_TABLE"} {
		handles[n] = nil_
	}
	typeNames["Diagnostic"] = "Diag"
	typeNames["CacheHashKey"] = "u32"
	typeNames["SymbolMap"] = "SymbolTable"
	typeNames["Number"] = "f64"
	typeNames["Message"] = "Msg"
	typeNames["signatureExtra"] = "Signature"
	handles["signatureExtra"] = "NIL_SIGNATURE"
	text, _ := os.ReadFile(filepath.Join(root, "src/text/known_atoms.blood"))
	for _, m := range regexp.MustCompile("(?m)^/// `(.*)`\\.?\\n(?:@inline\\n)?pub const (Atom\\.\\w+): Atom").FindAllStringSubmatch(string(text), -1) {
		if _, ok := knownAtoms[m[1]]; !ok {
			knownAtoms[m[1]] = m[2]
		}
	}
}

func elem(t types.Type) types.Type {
	if p, ok := types.Unalias(t).(*types.Pointer); ok {
		return types.Unalias(p.Elem())
	}
	return types.Unalias(t)
}

func isChecker(t types.Type) bool {
	if !checkMode || t == nil {
		return false
	}
	p, n := pkgOf(elem(t))
	return p == "checker" && n == "Checker"
}

// linkOf names the links record behind a pointer type.
func linkOf(t types.Type) string {
	if !checkMode || t == nil {
		return ""
	}
	p, n := pkgOf(elem(t))
	if p == "checker" && linkStores[n] != "" {
		return n
	}
	return ""
}

func isDiagOut(t types.Type) bool {
	if p, ok := types.Unalias(t).(*types.Pointer); ok && checkMode {
		if s, ok := types.Unalias(p.Elem()).(*types.Slice); ok {
			_, n := pkgOf(elem(s.Elem()))
			return n == "Diagnostic"
		}
	}
	return false
}

// pooled says whether slices of t are pooled lists.
func pooled(t types.Type) bool {
	if !checkMode {
		return false
	}
	s, ok := types.Unalias(t).Underlying().(*types.Slice)
	if !ok {
		return false
	}
	switch cls(s.Elem()) {
	case cNode, cSym, cHandle:
		_, n := pkgOf(elem(s.Elem()))
		return n != "Diagnostic"
	}
	_, n := pkgOf(s.Elem())
	return n == "TupleElementInfo" || n == "VarianceFlags" || n == "ElementFlags"
}

func isAnySlice(t types.Type) bool {
	s, ok := types.Unalias(t).(*types.Slice)
	if !ok {
		return false
	}
	i, ok := s.Elem().Underlying().(*types.Interface)
	return ok && i.Empty()
}

func checkTyName(t types.Type, param bool) string {
	if !checkMode {
		return ""
	}
	if linkOf(t) != "" {
		return "u32"
	}
	if isDiagOut(t) {
		return "DiagOut"
	}
	if isAnySlice(t) {
		if param {
			return "[str]"
		}
		return "Vec<str>"
	}
	if pooled(t) {
		return "List<" + tyName(types.Unalias(t).Underlying().(*types.Slice).Elem(), false) + ">"
	}
	p, n := pkgOf(elem(t))
	switch {
	case p == "checker" && (n == "Relation" || n == "IterationTypesResolver"):
		return n
	case p == "checker" && n == "TypeComparer":
		return "TypeComparer"
	case p == "evaluator" && n == "Result":
		return "EvalResult"
	case p == "diagnostics" && n == "Message":
		return "Msg"
	}
	if s, ok := types.Unalias(t).(*types.Signature); ok {
		xs := []string{"mut Checker"}
		for i := 0; i < s.Params().Len(); i++ {
			if !isChecker(s.Params().At(i).Type()) {
				xs = append(xs, tyName(s.Params().At(i).Type(), true))
			}
		}
		r := "()"
		if s.Results().Len() == 1 {
			r = tyName(s.Results().At(0).Type(), false)
		} else if s.Results().Len() > 1 {
			r = tyName(s.Results(), false)
		}
		return "(" + strings.Join(xs, ", ") + ") -> " + r
	}
	if i, ok := types.Unalias(t).(*types.Interface); ok && i.Empty() {
		return "Value"
	}
	return ""
}

func isRelation(t types.Type) bool {
	p, n := pkgOf(elem(t))
	return p == "checker" && (n == "Relation" || n == "IterationTypesResolver")
}

// ---------- names as atoms ----------

var atomParam = regexp.MustCompile(`(^n|N)ame$`)
var atomFunc = regexp.MustCompile(`Name$|Name(From|Of|For)\w+$`)

// atomName says whether a string parameter or result with this name is an `Atom`.
func atomName(n string, f bool) bool {
	if !checkMode {
		return false
	}
	if f {
		return atomFunc.MatchString(n) && !strings.Contains(n, "TypeName") && !strings.HasPrefix(n, "symbol")
	}
	return (atomParam.MatchString(n) || n == "id") && n != "fileName" && n != "typeName"
}

func (g *gen) isAtom(e ast.Expr) bool {
	if !checkMode || cls(info.TypeOf(e)) != cStr {
		return false
	}
	switch e := ast.Unparen(e).(type) {
	case *ast.Ident:
		o := info.Uses[e]
		if o == nil {
			o = info.Defs[e]
		}
		if c, ok := o.(*types.Const); ok {
			return strings.HasPrefix(c.Name(), "InternalSymbolName")
		}
		return g.atoms[o]
	case *ast.SelectorExpr:
		if s := info.Selections[e]; s != nil {
			switch cls(info.TypeOf(e.X)) {
			case cNode, cSym:
				return e.Sel.Name == "Text" || e.Sel.Name == "Name"
			}
			if linkOf(info.TypeOf(e.X)) != "" || cls(info.TypeOf(e.X)) == cHandle {
				return true
			}
			return atomName(e.Sel.Name, false)
		}
		return strings.HasPrefix(e.Sel.Name, "InternalSymbolName")
	case *ast.CallExpr:
		o := calleeObj(e.Fun)
		if o == nil {
			return false
		}
		if s, ok := ast.Unparen(e.Fun).(*ast.SelectorExpr); ok {
			switch cls(info.TypeOf(s.X)) {
			case cNode, cSym:
				return o.Name() == "Text" || o.Name() == "Name"
			case cHandle:
				return true
			}
		}
		return atomName(o.Name(), true)
	}
	return false
}

// atom writes a string expression as an atom.
func (g *gen) atom(e ast.Expr) string {
	if tv := info.Types[e]; tv.Value != nil && tv.Value.Kind() == constant.String {
		s := constant.StringVal(tv.Value)
		if id := calleeObj(e); id != nil && strings.HasPrefix(id.Name(), "InternalSymbolName") {
			return "Atom.INTERNAL_" + upperSnake(strings.TrimPrefix(id.Name(), "InternalSymbolName"))
		}
		if s == "" {
			return "Atom { i: 0 }"
		}
		if k, ok := knownAtoms[s]; ok {
			return k
		}
		return "c.a.intern(" + quote(s) + ")"
	}
	x := g.expr(e)
	if g.isAtom(e) {
		return x
	}
	return "c.a.intern(" + x + ")"
}

// text writes a string expression as characters.
func (g *gen) text(e ast.Expr) string {
	x := g.expr(e)
	if g.isAtom(e) {
		return "c.a.str(" + x + ")"
	}
	return x
}

// ---------- slices ----------

// scan finds which locals of the function are built up as `Vec`s, and which strings are atoms.
func (g *gen) scan(d *ast.FuncDecl) {
	g.vecs = map[types.Object]bool{}
	g.atoms = map[types.Object]bool{}
	if !checkMode {
		return
	}
	for _, f := range d.Type.Params.List {
		for _, n := range f.Names {
			if o := info.Defs[n]; cls(o.Type()) == cStr && atomName(n.Name, false) {
				g.atoms[o] = true
			}
		}
	}
	if d.Body == nil {
		return
	}
	obj := func(e ast.Expr) types.Object {
		id, ok := ast.Unparen(e).(*ast.Ident)
		if !ok {
			return nil
		}
		if o := info.Defs[id]; o != nil {
			return o
		}
		return info.Uses[id]
	}
	for i := 0; i < 2; i++ {
		ast.Inspect(d.Body, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.AssignStmt:
				for i, l := range n.Lhs {
					if ix, ok := l.(*ast.IndexExpr); ok {
						if o := obj(ix.X); o != nil && cls(o.Type()) == cSlice {
							g.vecs[o] = true
						}
					}
					o := obj(l)
					if o == nil {
						continue
					}
					if len(n.Rhs) != len(n.Lhs) {
						if c, ok := ast.Unparen(n.Rhs[0]).(*ast.CallExpr); ok && cls(o.Type()) == cStr {
							if f := calleeObj(c.Fun); f != nil && atomName(f.Name(), true) {
								g.atoms[o] = true
							}
						}
						continue
					}
					r := n.Rhs[i]
					switch cls(o.Type()) {
					case cStr:
						if g.isAtom(r) {
							g.atoms[o] = true
						}
					case cSlice:
						if g.builds(r) {
							g.vecs[o] = true
						}
					}
				}
			case *ast.ValueSpec:
				for i, id := range n.Names {
					if o := info.Defs[id]; o != nil && i < len(n.Values) && cls(o.Type()) == cSlice && g.builds(n.Values[i]) {
						g.vecs[o] = true
					}
				}
			}
			return true
		})
	}
}

// builds says whether an expression makes a slice that the function then owns.
func (g *gen) builds(e ast.Expr) bool {
	switch e := ast.Unparen(e).(type) {
	case *ast.CompositeLit:
		return true
	case *ast.CallExpr:
		if id, ok := e.Fun.(*ast.Ident); ok && info.Uses[id] != nil && info.Uses[id].Pkg() == nil {
			return id.Name == "append" || id.Name == "make"
		}
		if o := calleeObj(e.Fun); o != nil && (pkgShort(o) == "core" && o.Name() != "Concatenate" || o.Pkg() != nil && o.Pkg().Path() == "slices") {
			return true
		}
	}
	return false
}

// rep is how a pooled slice expression is represented: "list", "vec" or "nodes" (an `Ast` node list).
func (g *gen) rep(e ast.Expr, x string) string {
	if _, ok := g.unNodes(x); ok {
		return "nodes"
	}
	e = ast.Unparen(e)
	if g.builds(e) {
		return "vec"
	}
	switch e := e.(type) {
	case *ast.Ident:
		o := info.Uses[e]
		if o == nil {
			o = info.Defs[e]
		}
		if g.vecs[o] {
			return "vec"
		}
	case *ast.SelectorExpr:
		if cls(info.TypeOf(e.X)) != cHandle && linkOf(info.TypeOf(e.X)) == "" {
			_, n := pkgOf(elem(info.TypeOf(e.X)))
			switch n {
			case "Relater", "InferenceState", "FlowState", "Checker", "NodeBuilderContext":
				return "vec"
			}
		}
	case *ast.SliceExpr:
		return g.rep(e.X, g.expr(e.X))
	}
	return "list"
}

// asList writes a pooled slice expression as a `List`.
func (g *gen) asList(e ast.Expr) string {
	if isNil(e) {
		return "List { i: 0 }"
	}
	x := g.expr(e)
	switch g.rep(e, x) {
	case "list":
		return x
	}
	return "c.list(" + x + ")"
}

func (g *gen) asVec(e ast.Expr) string {
	if isNil(e) {
		return "[]"
	}
	x := g.expr(e)
	if g.rep(e, x) == "list" {
		return "c.vec(" + x + ")"
	}
	return x
}

// ---------- fields ----------

func fieldAccessor(prefix, f string) string {
	if strings.HasPrefix(f, prefix+"_") {
		return f
	}
	return prefix + "_" + f
}

// declaring finds the struct that declares a selected field, through embedding.
func declaring(e *ast.SelectorExpr) string {
	s := info.Selections[e]
	if s == nil || s.Kind() != types.FieldVal {
		return ""
	}
	t := elem(s.Recv())
	ix := s.Index()
	for _, i := range ix[:len(ix)-1] {
		t = elem(t.Underlying().(*types.Struct).Field(i).Type())
	}
	_, n := pkgOf(t)
	return n
}

// checkField writes a field read of the checker's records; "" when it isn't one.
func (g *gen) checkField(e *ast.SelectorExpr) string {
	xt := info.TypeOf(e.X)
	if n := linkOf(xt); n != "" {
		x := g.expr(e.X)
		if n == "ValueSymbolLinks" && e.Sel.Name == "extra" {
			return x
		}
		if h, ok := pagedLinks[n]; ok {
			if h == "" {
				return "c." + linkStores[n] + ".get(" + x + ")"
			}
			return h + " { i: c." + linkStores[n] + ".get(" + x + ") }"
		}
		if n == "EnumMemberLinks" {
			return "c.enum_member_links.rows[" + x + "]"
		}
		return "c." + linkStores[n] + ".rows[" + x + "]." + snake(e.Sel.Name)
	}
	if cls(xt) == cHandle {
		x := g.expr(e.X)
		d := declaring(e)
		if e.Sel.Name == "id" {
			return x + ".i"
		}
		if e.Sel.Name == "extra" {
			return x
		}
		if p := recPrefix[d]; p != "" {
			return "c." + fieldAccessor(p, snake(e.Sel.Name)) + "(" + x + ")"
		}
	}
	return ""
}

// checkAssign writes `lhs op= rhs` for the checker's records and caches.
func (g *gen) checkAssign(l ast.Expr, tok token.Token, r ast.Expr) bool {
	if !checkMode {
		return false
	}
	lt := info.TypeOf(l)
	if ix, ok := ast.Unparen(l).(*ast.IndexExpr); ok && cls(info.TypeOf(ix.X)) == cMap && g.cache(ix.X) {
		g.w("%s.set(%s, %s)", g.expr(ix.X), g.key(ix.Index), g.word(r, lt))
		return true
	}
	s, ok := ast.Unparen(l).(*ast.SelectorExpr)
	if !ok {
		return false
	}
	xt := info.TypeOf(s.X)
	v := ""
	if tok == token.ASSIGN {
		v = g.value(r, lt)
	} else {
		v = g.expr(r)
	}
	op := func(get string) string {
		switch tok {
		case token.OR_ASSIGN:
			return get + " | " + g.paren(r)
		case token.AND_NOT_ASSIGN:
			return get + " & ~" + g.paren(r)
		case token.AND_ASSIGN:
			return get + " & " + g.paren(r)
		case token.ADD_ASSIGN:
			return get + " + " + v
		}
		return v
	}
	if n := linkOf(xt); n != "" {
		if _, ok := pagedLinks[n]; ok {
			w := v
			if pagedLinks[n] != "" {
				w = g.word(r, lt)
			}
			g.w("c.%s.set(%s, %s)", linkStores[n], g.expr(s.X), op2(op, "c."+linkStores[n]+".get("+g.expr(s.X)+")", tok, w))
			return true
		}
		if tok == token.AND_NOT_ASSIGN {
			g.w("%s &= ~%s", g.checkField(s), g.paren(r))
		} else {
			g.w("%s %s %s", g.checkField(s), tok, v)
		}
		return true
	}
	if cls(xt) == cHandle {
		p := recPrefix[declaring(s)]
		if p == "" {
			return false
		}
		f := snake(s.Sel.Name)
		x := g.expr(s.X)
		if tok == token.OR_ASSIGN && f == "object_flags" {
			g.w("c.add_object_flags(%s, %s)", x, v)
			return true
		}
		g.w("c.set_%s(%s, %s)", fieldAccessor(p, f), x, op("c."+fieldAccessor(p, f)+"("+x+")"))
		return true
	}
	return false
}

func op2(op func(string) string, get string, tok token.Token, w string) string {
	if tok == token.ASSIGN {
		return w
	}
	return op(get)
}

// value writes an expression for a place of type t: lists as lists, names as atoms.
func (g *gen) value(e ast.Expr, t types.Type) string {
	if t != nil && pooled(t) {
		return g.asList(e)
	}
	if t != nil && isNil(e) {
		return zero(t)
	}
	return g.exprT(e, t)
}

// word writes a handle or number as the `u32` a map holds.
func (g *gen) word(e ast.Expr, t types.Type) string {
	if isNil(e) {
		return "0"
	}
	x := g.value(e, t)
	switch cls(info.TypeOf(e)) {
	case cNode, cSym, cHandle, cSlice:
		return x + ".i"
	case cInt:
		return x + ".to_u32()"
	case cBool:
		return "bool_u32(" + x + ")"
	case cStr:
		return g.atom(e) + ".i"
	}
	return x
}

// cache says whether a map expression is one of the checker's keyed caches.
func (g *gen) cache(e ast.Expr) bool {
	s, ok := ast.Unparen(e).(*ast.SelectorExpr)
	if !ok || !checkMode {
		return false
	}
	mt := types.Unalias(info.TypeOf(e)).Underlying().(*types.Map)
	switch cls(mt.Elem()) {
	case cNode, cSym, cHandle, cUint, cInt, cBool:
		return isChecker(info.TypeOf(s.X)) || cls(info.TypeOf(s.X)) == cHandle
	}
	return pooled(mt.Elem()) && isChecker(info.TypeOf(s.X))
}

// key writes a map key as the `u32` or `u64` its cache uses.
func (g *gen) key(e ast.Expr) string {
	if c, ok := ast.Unparen(e).(*ast.CompositeLit); ok {
		var xs []string
		for _, x := range c.Elts {
			if kv, ok := x.(*ast.KeyValueExpr); ok {
				x = kv.Value
			}
			xs = append(xs, g.word(x, info.TypeOf(x)))
		}
		if len(xs) == 2 {
			return "pair(" + strings.Join(xs, ", ") + ")"
		}
		return "c.key([" + strings.Join(xs, ", ") + "])"
	}
	return g.word(e, info.TypeOf(e))
}

// cacheRead writes `m[k]`.
func (g *gen) cacheRead(ix *ast.IndexExpr) string {
	mt := types.Unalias(info.TypeOf(ix.X)).Underlying().(*types.Map)
	got := g.expr(ix.X) + ".get(" + g.key(ix.Index) + ")"
	switch cls(mt.Elem()) {
	case cNode, cSym, cHandle:
		return tyName(mt.Elem(), false) + " { i: " + got + " }"
	case cSlice:
		return "List { i: " + got + " }"
	case cBool:
		return got + " != 0"
	}
	return got
}

// ---------- calls ----------

var stores = regexp.MustCompile(`LinkStore$|inkStore$`)

// checkCall writes calls that differ in the checker; "" for the usual path.
func (g *gen) checkCall(c *ast.CallExpr) string {
	if !checkMode {
		return ""
	}
	s, ok := ast.Unparen(c.Fun).(*ast.SelectorExpr)
	if !ok {
		return ""
	}
	xt := info.TypeOf(s.X)
	if xt == nil {
		return ""
	}
	name := s.Sel.Name
	_, tn := pkgOf(elem(xt))
	if stores.MatchString(tn) && len(c.Args) == 1 {
		key := g.expr(c.Args[0]) + ".i"
		base := g.expr(s.X)
		n := ""
		for k, v := range linkStores {
			if "c."+v == base {
				n = k
			}
		}
		_, paged := pagedLinks[n]
		if base == "c.merged_symbols" {
			return "Symbol { i: c.merged_symbols.get(" + key + ") }"
		}
		switch name {
		case "Get":
			if paged {
				return key
			}
			return base + ".at(" + key + ")"
		case "TryGet":
			if paged {
				return key
			}
			return base + ".peek(" + key + ")"
		case "Has":
			if paged {
				return base + ".get(" + key + ") != 0"
			}
			return base + ".peek(" + key + ") != 0"
		}
	}
	if tn == "Set" && len(c.Args) == 1 {
		if f, ok := ast.Unparen(s.X).(*ast.SelectorExpr); ok && isChecker(info.TypeOf(f.X)) {
			k := g.key(c.Args[0])
			switch name {
			case "Has":
				return g.expr(s.X) + ".get(" + k + ") != 0"
			case "Add":
				return g.expr(s.X) + ".set(" + k + ", 1)"
			case "Delete":
				return g.expr(s.X) + ".set(" + k + ", 0)"
			}
		}
	}
	if n := linkOf(xt); n != "" {
		x := g.expr(s.X)
		row := "c." + linkStores[n] + ".rows[" + x + "]."
		if strings.HasPrefix(name, "get") {
			return row + snake(strings.TrimPrefix(name, "get"))
		}
		if strings.HasPrefix(name, "set") && len(c.Args) == 2 {
			return row + snake(strings.TrimPrefix(name, "set")) + " = " + g.value(c.Args[1], info.TypeOf(c.Args[1]))
		}
	}
	if cls(xt) == cHandle {
		x := g.expr(s.X)
		as := g.args(c)
		if tn == "TypeMapper" {
			switch name {
			case "Map":
				return "c.map_type_with(" + x + ", " + as[0] + ")"
			case "MapsThisOnly":
				return "c.maps_this_only(" + x + ")"
			}
		}
		if tn == "Diagnostic" {
			return "c.diag_" + snake(name) + "(" + strings.Join(append([]string{x}, as...), ", ") + ")"
		}
		p := recPrefix[tn]
		if p == "" {
			return ""
		}
		if strings.HasPrefix(name, "As") && len(c.Args) == 0 {
			return x
		}
		switch name {
		case "TargetInterfaceType", "TargetTupleType":
			return "c.object_target(" + x + ")"
		case "Distributed":
			return "c.distributed(" + x + ")"
		case "Id":
			return x + ".i"
		}
		if strings.HasPrefix(name, "set") && len(name) > 3 && name[3] >= 'A' && name[3] <= 'Z' {
			return "c.set_" + fieldAccessor(p, snake(name[3:])) + "(" + strings.Join(append([]string{x}, as...), ", ") + ")"
		}
		if strings.HasPrefix(name, "get") && len(name) > 3 && name[3] >= 'A' && name[3] <= 'Z' {
			name = name[3:]
		}
		return "c." + fieldAccessor(p, snake(name)) + "(" + strings.Join(append([]string{x}, as...), ", ") + ")"
	}
	return ""
}

// checkFree says whether a function of the checker package becomes a method on Checker.
func checkFree(o types.Object) bool {
	f, ok := o.(*types.Func)
	return ok && checkMode && pkgShort(o) == "checker" && f.Type().(*types.Signature).Recv() == nil
}

// ---------- stubs ----------

type stub struct {
	name, text, file string
	exported         bool
}

// closureStubs are the functions that the reference keeps in fields of the checker.
var closureStubs = []stub{
	{"Checker.resolve_name", "pub fn Checker.resolve_name(mut c: Checker, location: Node, name: Atom, meaning: u32, name_not_found_message: Msg, is_use: bool, exclude_globals: bool) -> Symbol", "checker.go", false},
	{"Checker.resolve_name_for_symbol_suggestion", "pub fn Checker.resolve_name_for_symbol_suggestion(mut c: Checker, location: Node, name: Atom, meaning: u32, name_not_found_message: Msg, is_use: bool, exclude_globals: bool) -> Symbol", "checker.go", false},
}

// signatureLine is the header of a function as funcDecl writes it, without the brace.
func signatureLine(g *gen, d *ast.FuncDecl) string {
	sub := *g
	sub.b = strings.Builder{}
	sub.header = true
	sub.ind = 0
	sub.funcDecl(d)
	return strings.TrimSuffix(strings.TrimSpace(sub.b.String()), " {")
}

// writeStubs writes a `todo` body for every checker function that src doesn't define yet.
func writeStubs(root string, all []stub) {
	have := map[string]bool{}
	types_ := map[string]bool{"Vec": true, "Option": true, "Map": true, "Set": true}
	filepath.Walk(filepath.Join(root, "src"), func(p string, _ os.FileInfo, err error) error {
		if err == nil && strings.HasSuffix(p, ".blood") && filepath.Base(p) != "stubs_gen.blood" {
			b, _ := os.ReadFile(p)
			for _, m := range regexp.MustCompile(`(?m)^(?:pub |priv )?fn (Checker\.\w+)`).FindAllStringSubmatch(string(b), -1) {
				have[m[1]] = true
			}
			if strings.Contains(string(b), "namespace ts\n") {
				for _, m := range regexp.MustCompile(`(?m)^pub (?:struct|enum|trait|resource) (\w+)`).FindAllStringSubmatch(string(b), -1) {
					types_[m[1]] = true
				}
			}
		}
		return nil
	})
	// `GetX` in services or exports and the internal `getX` have one name here: it belongs to the internal function.
	all = append(all, closureStubs...)
	internal := map[string]bool{}
	for _, s := range all {
		internal[s.name] = internal[s.name] || !s.exported
	}
	// Except TypeToString, which the checker itself calls everywhere.
	const shared = "Checker.type_to_string"
	internal[shared] = false
	all = slices.DeleteFunc(all, func(s stub) bool { return s.name == shared && !s.exported })
	all = slices.DeleteFunc(all, func(s stub) bool { return s.exported && internal[s.name] })
	sort.SliceStable(all, func(i, j int) bool { return all[i].file < all[j].file })
	var b strings.Builder
	b.WriteString("// Generated by tools/port/stubs.sh: every checker function of the reference that isn't ported yet. Do not edit, and don't\n// commit: `stubs.sh` drops a stub once a file under src defines the function.\nnamespace ts\n")
	file, n, skipped := "", 0, 0
next:
	for _, s := range all {
		if have[s.name] {
			continue
		}
		for _, m := range regexp.MustCompile(`\b[A-Z]\w*`).FindAllString(s.text, -1) {
			if !types_[m] {
				skipped++
				continue next
			}
		}
		if strings.Contains(s.text, ") -> (mut") || strings.Contains(s.text, "[(mut") {
			skipped++
			continue
		}
		have[s.name] = true
		if s.file != file {
			file = s.file
			fmt.Fprintf(&b, "\n// ---- %s\n", file)
		}
		n++
		// A stub writes to the checker where its signature says so. Without that, `blood check` accepts callers that hold a
		// view of the checker across the call, and refuses them once the function has a real body.
		writes := ""
		if strings.Contains(s.text, "(mut c: Checker") {
			writes = "c.was_canceled = true; "
		}
		fmt.Fprintf(&b, "%s { %stodo(%q) }\n", s.text, writes, s.name[len("Checker."):])
	}
	if err := os.WriteFile(filepath.Join(root, "src/check/stubs_gen.blood"), []byte(b.String()), 0o644); err != nil {
		panic(err)
	}
	fmt.Printf("%d functions left as stubs; %d more need a type that src doesn't define yet\n", n, skipped)
}
