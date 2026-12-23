package main

import (
	"fmt"
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"regexp"
	"strconv"
	"strings"
)

func quote(s string) string {
	var b strings.Builder
	b.WriteByte('"')
	rs := []rune(s)
	for i, r := range rs {
		switch r {
		case '"':
			b.WriteString("\\\"")
		case '\\':
			b.WriteString("\\\\")
		case '\n':
			b.WriteString("\\n")
		case '\r':
			b.WriteString("\\r")
		case '\t':
			b.WriteString("\\t")
		case '$':
			if i+1 < len(rs) && (rs[i+1] == '{' || rs[i+1] == '_' || rs[i+1] == '$' || rs[i+1] >= 'a' && rs[i+1] <= 'z' || rs[i+1] >= 'A' && rs[i+1] <= 'Z') {
				b.WriteString("$$")
			} else {
				b.WriteByte('$')
			}
		default:
			if r < 32 || r > 126 {
				fmt.Fprintf(&b, "\\u{%X}", r)
			} else {
				b.WriteRune(r)
			}
		}
	}
	b.WriteByte('"')
	return b.String()
}

func constName(c types.Object) string {
	_, tn := pkgOf(c.Type())
	if tn == "Kind" {
		return "Kind." + strings.TrimPrefix(c.Name(), "Kind")
	}
	if p, ok := enumTypes[tn]; ok {
		return tn + "." + strings.TrimPrefix(c.Name(), p)
	}
	if b, ok := c.Type().Underlying().(*types.Basic); ok && b.Info()&types.IsInteger != 0 && tn != "" {
		return c.Name()
	}
	return upperSnake(c.Name())
}

func (g *gen) unNodes(x string) (string, bool) {
	p := g.at() + ".nodes"
	if strings.HasPrefix(x, p+"(") && balanced(x[len(p):]) {
		return x[len(p)+1 : len(x)-1], true
	}
	return x, false
}

func isEnumConst(s string) bool {
	return regexp.MustCompile(`^[A-Z]\w*\.[A-Z]\w*$`).MatchString(s) && !strings.HasPrefix(s, "TextRange.")
}

func (g *gen) exprT(e ast.Expr, t types.Type) string {
	if checkMode && t != nil && !isNil(e) {
		if checkTyName(t, false) == "Value" {
			switch cls(info.TypeOf(e)) {
			case cStr:
				return ".Str(" + g.atom(e) + ")"
			case cBool:
				return ".Bool(" + g.expr(e) + ")"
			}
		}
	}
	if t != nil && isNil(e) {
		return zero(t)
	}
	if t != nil && cls(t) == cStr {
		if tv, ok := info.Types[e]; ok && tv.Value != nil {
			return g.expr(e)
		}
	}
	return g.expr(e)
}

func (g *gen) owned(e ast.Expr) string {
	x := g.expr(e)
	if isNil(e) {
		return "[]"
	}
	if cls(info.TypeOf(e)) == cSlice && !strings.HasPrefix(x, "[") && !strings.HasSuffix(x, ".to_vec()") {
		return x + ".to_vec()"
	}
	return x
}

func (g *gen) paren(e ast.Expr) string {
	s := g.expr(e)
	switch b := ast.Unparen(e).(type) {
	case *ast.BinaryExpr:
		_ = b
		if !strings.HasPrefix(s, "(") || !balanced(s) {
			return "(" + s + ")"
		}
	}
	if strings.HasPrefix(s, "if ") || strings.Contains(s, " == ") && !strings.HasPrefix(s, "(") && !strings.HasSuffix(s, ")") {
		return "(" + s + ")"
	}
	return s
}

func balanced(s string) bool {
	d := 0
	for i, r := range s {
		if r == '(' {
			d++
		} else if r == ')' {
			d--
			if d == 0 {
				return i == len(s)-1
			}
		}
	}
	return false
}

func prec(op token.Token) int {
	switch op {
	case token.MUL, token.QUO, token.REM:
		return 10
	case token.ADD, token.SUB:
		return 9
	case token.SHL, token.SHR:
		return 8
	case token.AND, token.AND_NOT:
		return 7
	case token.XOR:
		return 6
	case token.OR:
		return 5
	case token.LSS, token.LEQ, token.GTR, token.GEQ:
		return 4
	case token.EQL, token.NEQ:
		return 3
	case token.LAND:
		return 2
	case token.LOR:
		return 1
	}
	return 0
}

func (g *gen) operand(e ast.Expr, p int, right bool) string {
	s := g.expr(e)
	if pe, ok := e.(*ast.ParenExpr); ok {
		e = pe.X
		if b, ok := ast.Unparen(e).(*ast.BinaryExpr); ok {
			if q := prec(b.Op); q > p || q == p && !right {
				return strings.TrimSuffix(strings.TrimPrefix(s, "("), ")")
			}
		}
		return s
	}
	if b, ok := e.(*ast.BinaryExpr); ok {
		if q := prec(b.Op); q < p || q == p && right {
			return "(" + s + ")"
		}
		return s
	}
	if p > 3 && (strings.Contains(s, " == ") || strings.HasPrefix(s, "if ")) && !balanced(s) && regexp.MustCompile(`== \.\w+$`).MatchString(s) {
		return "(" + s + ")"
	}
	return s
}

func isIntCast(s string) bool { return strings.HasSuffix(s, ".to_i32()") }
func stripCast(s string) string {
	return strings.TrimSuffix(s, ".to_i32()")
}

func (g *gen) index(e ast.Expr) string {
	if tv, ok := info.Types[e]; ok && tv.Value != nil {
		return tv.Value.ExactString()
	}
	s := g.expr(e)
	if isIntCast(s) && !strings.ContainsAny(strings.TrimSuffix(s, ".to_i32()"), "+-* ") {
		return stripCast(s)
	}
	if b, ok := ast.Unparen(e).(*ast.BinaryExpr); ok {
		l, r := g.expr(b.X), g.expr(b.Y)
		_, lc := info.Types[b.X]
		_ = lc
		lk := isIntCast(l) || info.Types[b.X].Value != nil
		rk := isIntCast(r) || info.Types[b.Y].Value != nil
		if lk && rk {
			return stripCast(l) + " " + b.Op.String() + " " + stripCast(r)
		}
		return "(" + s + ").to_u64()"
	}
	return s + ".to_u64()"
}

func (g *gen) expr(e ast.Expr) string {
	switch e := e.(type) {
	case *ast.ParenExpr:
		s := g.expr(e.X)
		if _, ok := e.X.(*ast.BinaryExpr); !ok {
			return s
		}
		return "(" + s + ")"
	case *ast.Ident:
		return g.ident(e)
	case *ast.BasicLit:
		switch e.Kind {
		case token.STRING:
			return quote(constant.StringVal(info.Types[e].Value))
		case token.CHAR:
			v, _ := constant.Int64Val(info.Types[e].Value)
			switch {
			case v == '\'':
				return "'\\''"
			case v == '\\':
				return "'\\\\'"
			case v == '\n':
				return "'\\n'"
			case v == '\r':
				return "'\\r'"
			case v == '\t':
				return "'\\t'"
			case v >= 32 && v < 127:
				return "'" + string(rune(v)) + "'"
			}
			return fmt.Sprintf("0x%x", v)
		}
		return e.Value
	case *ast.SelectorExpr:
		return g.selector(e)
	case *ast.StarExpr:
		return g.expr(e.X)
	case *ast.UnaryExpr:
		return g.unary(e)
	case *ast.BinaryExpr:
		return g.binary(e)
	case *ast.CallExpr:
		return g.call(e)
	case *ast.IndexExpr:
		xt := info.TypeOf(e.X)
		if cls(xt) == cMap && g.cache(e.X) {
			return g.cacheRead(e)
		}
		x := g.expr(e.X)
		switch cls(xt) {
		case cMap:
			mt := types.Unalias(xt).Underlying().(*types.Map)
			k := g.expr(e.Index)
			if copyType(mt.Elem()) {
				return fmt.Sprintf("(%s.get(%s) ?? %s)", x, k, zero(mt.Elem()))
			}
			return fmt.Sprintf("%s.get_view(%s)", x, k)
		case cStr:
			return fmt.Sprintf("%s.byte(%s)", x, g.index(e.Index))
		case cFunc:
			return x
		}
		if l, ok := g.unNodes(x); ok {
			return fmt.Sprintf("%s.at(%s, %s)", g.at(), l, strings.Replace(g.index(e.Index), ".to_u64()", ".to_u32()", 1))
		}
		if pooled(xt) && g.rep(e.X, x) == "list" {
			return fmt.Sprintf("c.at(%s, %s)", x, strings.Replace(g.index(e.Index), ".to_u64()", ".to_u32()", 1))
		}
		return fmt.Sprintf("%s[%s]", x, g.index(e.Index))
	case *ast.IndexListExpr:
		return g.expr(e.X)
	case *ast.SliceExpr:
		lo, hi := "", ""
		if e.Low != nil {
			lo = g.index(e.Low)
		}
		if e.High != nil {
			hi = g.index(e.High)
		}
		if x := g.expr(e.X); pooled(info.TypeOf(e.X)) && g.rep(e.X, x) == "list" {
			if lo == "" {
				lo = "0"
			}
			if hi == "" {
				hi = "c.len(" + x + ")"
			}
			return "c.slice(" + x + ", " + strings.Replace(lo, ".to_u64()", ".to_u32()", 1) + ", " + strings.Replace(hi, ".to_u64()", ".to_u32()", 1) + ")"
		}
		return fmt.Sprintf("%s[%s..%s]", g.expr(e.X), lo, hi)
	case *ast.CompositeLit:
		return g.composite(e)
	case *ast.FuncLit:
		return g.funcLit(e)
	case *ast.TypeAssertExpr:
		if k := cls(info.TypeOf(e.Type)); checkMode && (k == cHandle || k == cNode) && cls(info.TypeOf(e.X)) == k {
			return g.expr(e.X)
		}
		return g.expr(e.X) + "/* TODO as " + tyName(info.TypeOf(e.Type), false) + " */"
	case *ast.ArrayType, *ast.MapType:
		return tyName(info.TypeOf(e), false)
	}
	return fmt.Sprintf("TODO_%T", e)
}

func (g *gen) ident(e *ast.Ident) string {
	o := info.Uses[e]
	if o == nil {
		o = info.Defs[e]
	}
	if o != nil && o.Pkg() == nil {
		switch e.Name {
		case "nil":
			t := info.TypeOf(e)
			if b, ok := t.(*types.Basic); ok && b.Kind() == types.UntypedNil {
				return "NIL"
			}
			return zero(t)
		}
		return e.Name
	}
	if o != nil {
		if _, ok := o.(*types.PkgName); ok {
			return e.Name
		}
		if isCtxType(o.Type()) || isChecker(o.Type()) {
			return "c"
		}
		if _, ok := o.(*types.Func); ok && checkFree(o) {
			return "Checker." + snake(e.Name)
		}
		if g.u64[o] {
			return snake(e.Name) + ".to_i32()"
		}
		if _, ok := o.(*types.Const); ok && o.Parent() == o.Pkg().Scope() {
			return constName(o)
		}
		if v, ok := o.(*types.Var); ok && v.Parent() == o.Pkg().Scope() {
			return upperSnake(e.Name)
		}
	}
	return snake(e.Name)
}

func (g *gen) selector(e *ast.SelectorExpr) string {
	// package member
	if id, ok := e.X.(*ast.Ident); ok {
		if _, ok := info.Uses[id].(*types.PkgName); ok {
			o := info.Uses[e.Sel]
			switch o.(type) {
			case *types.Const:
				return constName(o)
			case *types.Var:
				if pkgShort(o) == "diagnostics" {
					return "." + e.Sel.Name
				}
				return upperSnake(e.Sel.Name)
			}
			if f, ok := o.(*types.Func); ok && pkgShort(o) == "ast" && f.Type().(*types.Signature).Params().Len() == 1 {
				return "{ n => " + g.at() + "." + snake(e.Sel.Name) + "(n) }"
			}
			return snake(e.Sel.Name)
		}
	}
	if tv, ok := info.Types[e.X]; ok && tv.IsType() {
		if f, ok := info.Uses[e.Sel].(*types.Func); ok {
			s := f.Type().(*types.Signature)
			var ps []string
			for i := 0; i < s.Params().Len(); i++ {
				ps = append(ps, fmt.Sprintf("n%d", i))
			}
			if len(ps) == 1 {
				ps[0] = "n"
			}
			rn := "p"
			if g.recv != nil {
				rn = snake(g.recv.Name())
			}
			as := ps
			if fi := fns[f]; fi != nil {
				as = g.withCtx(fi, ps)
			}
			return "{ mut " + rn + ", c, " + strings.Join(ps, ", ") + " => " + rn + "." + snake(e.Sel.Name) + "(" + strings.Join(as, ", ") + ") }"
		}
	}
	xt := info.TypeOf(e.X)
	if isCtxType(info.TypeOf(e)) || isChecker(info.TypeOf(e)) {
		return "c"
	}
	if checkMode {
		if sel := info.Selections[e]; sel != nil && sel.Kind() == types.MethodVal && isChecker(xt) {
			return "Checker." + snake(e.Sel.Name)
		}
		if s := g.checkField(e); s != "" {
			return s
		}
	}
	if isVisitorType(info.TypeOf(e)) {
		return "." + typeIdent(strings.TrimSuffix(e.Sel.Name, "Visitor"))
	}
	f := snake(e.Sel.Name)
	x := g.expr(e.X)
	switch cls(xt) {
	case cNode:
		switch e.Sel.Name {
		case "Flags":
			return g.at() + ".node_flags(" + x + ")"
		case "Loc":
			return g.cx() + ".loc(" + x + ")"
		case "Text":
			return g.cx() + ".text(" + x + ")"
		}
		if isFile(xt) && fileFields[e.Sel.Name] {
			return fileAt(g) + ".file(" + x + ")." + f
		}
		return fmt.Sprintf("%s.%s(%s)", g.at(), f, x)
	case cSym:
		if checkMode && e.Sel.Name == "Declarations" {
			return g.at() + ".nodes(" + g.at() + ".sym_declarations(" + x + "))"
		}
		return g.at() + ".sym_" + f + "(" + x + ")"
	case cList:
		if e.Sel.Name == "NodeList" {
			return x
		}
		if f == "nodes" {
			return fmt.Sprintf("%s.nodes(%s)", g.at(), x)
		}
		if f == "loc" {
			return g.cx() + ".list_loc(" + x + ")"
		}
		return fmt.Sprintf("%s.list_%s(%s)", g.at(), f, x)
	}
	return x + "." + f
}

func isFile(t types.Type) bool {
	if p, ok := types.Unalias(t).(*types.Pointer); ok {
		t = p.Elem()
	}
	_, n := pkgOf(t)
	return n == "SourceFile"
}

var fileFields = map[string]bool{"ScriptKind": true, "LanguageVariant": true, "IsDeclarationFile": true, "ExternalModuleIndicator": true, "CommonJSModuleIndicator": true, "ReferencedFiles": true, "TypeReferenceDirectives": true, "LibReferenceDirectives": true, "Pragmas": true, "CheckJsDirective": true}

func (g *gen) unary(e *ast.UnaryExpr) string {
	switch e.Op {
	case token.NOT:
		x := g.expr(e.X)
		if m := regexp.MustCompile(`^([^ ]+(?:\(.*\))?) == (\.\w+)$`).FindStringSubmatch(x); m != nil && balancedAll(m[1]) {
			return m[1] + " != " + m[2]
		}
		if _, ok := e.X.(*ast.ParenExpr); !ok && strings.Contains(x, " ") && !strings.HasSuffix(x, ")") {
			x = "(" + x + ")"
		}
		return "!" + x
	case token.AND:
		return g.expr(e.X)
	case token.SUB:
		return "-" + g.paren(e.X)
	case token.XOR:
		return "~" + g.paren(e.X)
	}
	return e.Op.String() + g.expr(e.X)
}

func balancedAll(s string) bool {
	d := 0
	for _, r := range s {
		if r == '(' {
			d++
		} else if r == ')' {
			d--
			if d < 0 {
				return false
			}
		}
	}
	return d == 0
}

func (g *gen) binary(e *ast.BinaryExpr) string {
	if tv := info.Types[e]; tv.Value != nil && tv.Value.Kind() == constant.String {
		return quote(constant.StringVal(tv.Value))
	}
	op := e.Op
	if checkMode && (op == token.EQL || op == token.NEQ) && cls(info.TypeOf(e.X)) == cStr && (g.isAtom(e.X) || g.isAtom(e.Y)) {
		return g.atom(e.X) + " " + op.String() + " " + g.atom(e.Y)
	}
	if op == token.EQL || op == token.NEQ {
		x, n := e.X, e.Y
		if isNil(x) {
			x, n = n, x
		}
		if isNil(n) {
			s := g.expr(x)
			pos := op == token.EQL
			switch cls(info.TypeOf(x)) {
			case cLinks:
				if pos {
					return s + " == 0"
				}
				return s + " != 0"
			case cNode, cList, cSym, cHandle, cOut:
				if strings.Contains(s, " ") && !strings.HasSuffix(s, ")") {
					s = "(" + s + ")"
				}
				if pos {
					return s + ".nil()"
				}
				return s + ".some()"
			case cSlice, cMap:
				if pooled(info.TypeOf(x)) && g.rep(x, s) == "list" {
					if pos {
						return s + ".nil()"
					}
					return s + ".some()"
				}
				if pos {
					return s + ".is_empty()"
				}
				return "!" + s + ".is_empty()"
			}
			if pos {
				return s + ".is_none()"
			}
			return s + ".is_some()"
		}
	}
	if op == token.ADD && cls(info.TypeOf(e)) == cStr {
		var parts []ast.Expr
		var flat func(x ast.Expr)
		flat = func(x ast.Expr) {
			if b, ok := ast.Unparen(x).(*ast.BinaryExpr); ok && b.Op == token.ADD {
				flat(b.X)
				flat(b.Y)
				return
			}
			parts = append(parts, x)
		}
		flat(e)
		out := "\""
		for _, p := range parts {
			if tv := info.Types[p]; tv.Value != nil {
				q := quote(constant.StringVal(tv.Value))
				out += q[1 : len(q)-1]
			} else {
				out += "${" + g.expr(p) + "}"
			}
		}
		return out + "\""
	}
	p := prec(op)
	l, r := g.operand(e.X, p, false), g.operand(e.Y, p, true)
	lv, rv := info.Types[e.X].Value, info.Types[e.Y].Value
	switch op {
	case token.EQL, token.NEQ, token.LSS, token.LEQ, token.GTR, token.GEQ:
		if isIntCast(l) && (rv != nil || isIntCast(r)) || isIntCast(r) && lv != nil {
			l, r = stripCast(l), stripCast(r)
			if strings.HasSuffix(l, ".len()") && r == "0" {
				b := strings.TrimSuffix(l, ".len()")
				if op == token.EQL {
					return b + ".is_empty()"
				}
				if op == token.NEQ || op == token.GTR {
					return "!" + b + ".is_empty()"
				}
			}
		}
		if cls(info.TypeOf(e.X)) == cKind && op != token.EQL && op != token.NEQ {
			return kindIndex(l) + " " + op.String() + " " + kindIndex(r)
		}
		if (isEnumConst(l) || isEnumConst(r)) && op != token.EQL && op != token.NEQ {
			l, r = shortKind(l), shortKind(r)
		} else if isEnumConst(l) || isEnumConst(r) {
			l, r = shortKind(l), shortKind(r)
			if strings.HasPrefix(l, ".") {
				l, r = r, l
			}
			if cls(info.TypeOf(e.X)) == cKind {
				if op == token.EQL {
					return l + " is " + r
				}
				if op == token.NEQ {
					return "!(" + l + " is " + r + ")"
				}
			}
		}
	case token.ADD, token.SUB:
		if isIntCast(l) && rv != nil && op == token.ADD {
			return "(" + stripCast(l) + " " + op.String() + " " + r + ").to_i32()"
		}
	case token.AND_NOT:
		return l + " & ~" + g.paren(e.Y)
	}
	return l + " " + op.String() + " " + r
}

// kindIndex is a kind as its number, for ordering: a range marker is a constant of its own.
func kindIndex(s string) string {
	if isEnumConst(s) {
		v := s[strings.IndexByte(s, '.')+1:]
		if strings.HasPrefix(v, "First") || strings.HasPrefix(v, "Last") {
			return "Kind" + v
		}
		return "Kind." + v + ".ix()"
	}
	return s + ".ix()"
}

func shortKind(s string) string {
	if isEnumConst(s) {
		return s[strings.IndexByte(s, '.'):]
	}
	return s
}

func (g *gen) composite(e *ast.CompositeLit) string {
	t := info.TypeOf(e)
	switch u := types.Unalias(t).Underlying().(type) {
	case *types.Slice, *types.Array:
		var et types.Type
		if s, ok := u.(*types.Slice); ok {
			et = s.Elem()
		} else {
			et = u.(*types.Array).Elem()
		}
		var xs []string
		for _, x := range e.Elts {
			if kv, ok := x.(*ast.KeyValueExpr); ok {
				x = kv.Value
			}
			xs = append(xs, g.exprT(x, et))
		}
		return "[" + strings.Join(xs, ", ") + "]"
	case *types.Map:
		if len(e.Elts) == 0 {
			return "[]"
		}
		var xs []string
		for _, x := range e.Elts {
			kv := x.(*ast.KeyValueExpr)
			xs = append(xs, g.expr(kv.Key)+" => "+g.expr(kv.Value))
		}
		return "TODO_map[" + strings.Join(xs, ", ") + "]"
	case *types.Struct:
		var xs []string
		for i, x := range e.Elts {
			if kv, ok := x.(*ast.KeyValueExpr); ok {
				ft := info.TypeOf(kv.Value)
				var fv types.Type
				for j := 0; j < u.NumFields(); j++ {
					if u.Field(j).Name() == kv.Key.(*ast.Ident).Name {
						fv = u.Field(j).Type()
					}
				}
				if isCtxType(ft) {
					continue
				}
				v := g.exprT(kv.Value, fv)
				if cls(fv) == cSlice {
					v = g.owned(kv.Value)
				}
				k := snake(kv.Key.(*ast.Ident).Name)
				if k == v {
					xs = append(xs, k)
				} else {
					xs = append(xs, k+": "+v)
				}
			} else {
				xs = append(xs, snake(u.Field(i).Name())+": "+g.expr(x))
			}
		}
		if len(xs) == 0 {
			return tyName(t, false) + " {}"
		}
		return tyName(t, false) + " { " + strings.Join(xs, ", ") + " }"
	}
	return "TODO_composite"
}

func (g *gen) funcLit(e *ast.FuncLit) string {
	sub := &gen{emit: g.emit, file: g.file, pkg: g.pkg, comments: g.comments, ind: g.ind + 1, fn: g.fn, sig: info.TypeOf(e).(*types.Signature), u64: g.u64, tmp: g.tmp, recv: g.recv}
	var ps []string
	if checkMode {
		sub.vecs, sub.atoms = g.vecs, g.atoms
		ps = append(ps, "mut c")
	}
	for _, f := range e.Type.Params.List {
		if isChecker(info.TypeOf(f.Type)) {
			continue
		}
		for _, n := range f.Names {
			ps = append(ps, snake(n.Name))
		}
	}
	h := strings.Join(ps, ", ")
	if h != "" {
		h += " "
	}
	if len(e.Body.List) == 1 {
		if r, ok := e.Body.List[0].(*ast.ReturnStmt); ok {
			return "{ " + h + "=> " + sub.retExprs(r.Results) + " }"
		}
	}
	sub.stmts(e.Body.List, true)
	return "{ " + h + "=>\n" + sub.b.String() + strings.Repeat("    ", g.ind) + "}"
}

// ---------- calls ----------

func (g *gen) args(c *ast.CallExpr) []string {
	sig, _ := info.TypeOf(c.Fun).(*types.Signature)
	if sig == nil {
		if s, ok := info.TypeOf(c.Fun).Underlying().(*types.Signature); ok {
			sig = s
		}
	}
	var out []string
	var variadic []string
	for i, a := range c.Args {
		if isCtxType(info.TypeOf(a)) || isChecker(info.TypeOf(a)) {
			continue
		}
		var t types.Type
		v := false
		if sig != nil {
			n := sig.Params().Len()
			if sig.Variadic() && i >= n-1 {
				if c.Ellipsis == token.NoPos {
					t = sig.Params().At(n - 1).Type().(*types.Slice).Elem()
					v = true
				}
			} else if i < n {
				t = sig.Params().At(i).Type()
			}
		}
		if isHoverOnly(t) {
			continue
		}
		x := g.exprT(a, t)
		if t != nil && cls(t) == cPtr && tyName(t, false) == "std.bytes.Bytes" {
			x = "mut " + x
		}
		if t != nil && cls(t) == cKind {
			x = shortKind(x)
		}
		if checkMode && t != nil {
			switch {
			case pooled(t) && pkgShort(calleeObj(c.Fun)) == "checker":
				x = g.asList(a)
			case v && checkTyName(t, false) == "Value":
				if cls(info.TypeOf(a)) == cStr {
					x = g.text(a)
				} else {
					x = "\"${" + g.expr(a) + "}\""
				}
			case cls(t) == cStr && sig != nil && i < sig.Params().Len():
				if atomName(sig.Params().At(i).Name(), false) || pkgShort(calleeObj(c.Fun)) == "ast" {
					x = g.atom(a)
				} else {
					x = g.text(a)
				}
			}
		}
		if v {
			variadic = append(variadic, x)
		} else {
			out = append(out, x)
		}
	}
	if sig != nil && sig.Variadic() && c.Ellipsis == token.NoPos {
		out = append(out, "["+strings.Join(variadic, ", ")+"]")
	}
	return out
}

var sliceMethods = map[string]string{"Statements": "", "Arguments": "", "Elements": "", "Members": "", "ModifierNodes": "modifiers", "Parameters": "", "TypeParameters": "", "TypeArguments": "", "Properties": "", "Children": ""}

func (g *gen) call(c *ast.CallExpr) string {
	if s := g.checkCall(c); s != "" {
		return s
	}
	fun := ast.Unparen(c.Fun)
	// conversion
	if tv, ok := info.Types[c.Fun]; ok && tv.IsType() {
		x := g.expr(c.Args[0])
		if info.Types[c.Args[0]].Value != nil && cls(tv.Type) != cStr {
			return x
		}
		k := cls(tv.Type)
		switch k {
		case cInt, cUint:
			if isEnumLike(tv.Type) {
				return tyName(tv.Type, false) + ".from(" + x + ")"
			}
			if isIntCast(x) {
				x = stripCast(x)
			}
			return g.paren2(x) + ".to_" + tyName(tv.Type, false) + "()"
		case cStr:
			if cls(info.TypeOf(c.Args[0])) == cStr {
				return x
			}
			return "to_str(" + x + ")"
		}
		return x
	}
	if ix, ok := fun.(*ast.IndexExpr); ok {
		fun = ix.X
	} else if ix, ok := fun.(*ast.IndexListExpr); ok {
		fun = ix.X
	}
	if id, ok := fun.(*ast.Ident); ok {
		o := info.Uses[id]
		if o != nil && o.Pkg() == nil {
			return g.builtin(id.Name, c)
		}
		as := g.args(c)
		if checkFree(o) {
			return "c." + snake(id.Name) + "(" + strings.Join(as, ", ") + ")"
		}
		if o != nil && cls(o.Type()) == cFunc && checkMode {
			as = append([]string{"mut c"}, as...)
		}
		if astMethod(o) {
			return g.at() + "." + snake(id.Name) + "(" + strings.Join(as, ", ") + ")"
		}
		if fi := fns[o]; fi != nil {
			as = g.withCtx(fi, as)
		} else if _, ok := o.(*types.Func); !ok {
			// a local function value
			return snake(id.Name) + "(" + strings.Join(as, ", ") + ")"
		}
		return snake(id.Name) + "(" + strings.Join(as, ", ") + ")"
	}
	s, ok := fun.(*ast.SelectorExpr)
	if !ok {
		return g.expr(fun) + "(" + strings.Join(g.args(c), ", ") + ")"
	}
	name := s.Sel.Name
	o := info.Uses[s.Sel]
	if id, ok := s.X.(*ast.Ident); ok {
		if pn, ok := info.Uses[id].(*types.PkgName); ok {
			return g.pkgCall(pn.Imported().Path(), name, o, c)
		}
	}
	xt := info.TypeOf(s.X)
	if isCtxType(info.TypeOf(c)) {
		return "c"
	}
	if isVisitorType(info.TypeOf(c)) {
		if name == "Visitor" {
			return ".Visit"
		}
		as := g.args(c)
		if len(as) > 0 {
			return "." + typeIdent(camel(strings.TrimPrefix(as[0][strings.LastIndexByte(as[0], '.')+1:], "visit_")))
		}
	}
	as := g.args(c)
	if _, n := pkgOf(elem(xt)); checkMode && n == "SymbolMap" {
		t := g.expr(s.X)
		switch name {
		case "Get":
			return g.at() + ".get(" + t + ", " + g.atom(c.Args[0]) + ")"
		case "Set":
			return g.at() + ".set(" + t + ", " + g.atom(c.Args[0]) + ", " + as[1] + ")"
		case "Len":
			return g.at() + ".table_len(" + t + ").to_i32()"
		}
	}
	if isVisitorType(xt) {
		v := g.expr(s.X)
		rn := "tx"
		if g.recv != nil {
			rn = snake(g.recv.Name())
		}
		return snake(name) + "(mut " + rn + ", mut c, " + v + ", " + strings.Join(as, ", ") + ")"
	}
	if isCtxType(xt) {
		if kind, ok := strings.CutPrefix(name, "Update"); ok && len(as) > 0 && kind != "SourceFile" {
			fields := as[1:]
			if kindFactory[kind] {
				fields = append([]string{"c.a.kind(" + as[0] + ")"}, fields...)
			}
			return "c.update(" + as[0] + ", c.a.new_" + snake(kind) + "(" + strings.Join(fields, ", ") + "))"
		}
		if strings.HasPrefix(name, "New") && len(as) > 1 && as[len(as)-1] == "TokenFlagsNone" && strings.HasSuffix(name, "Literal") {
			as = as[:len(as)-1]
		}
		if strings.HasPrefix(name, "New") && pkgShort(o) == "ast" && name != "NewNodeList" && name != "NewModifierList" && !textFactory[name] {
			return g.at() + "." + snake(name) + "(" + strings.Join(as, ", ") + ")"
		}
		return "c." + snake(name) + "(" + strings.Join(as, ", ") + ")"
	}
	x := g.expr(s.X)
	switch cls(xt) {
	case cNode:
		if name == "AsNode" || (strings.HasPrefix(name, "As") || strings.HasSuffix(name, "Data")) && len(c.Args) == 0 && cls(info.TypeOf(c)) == cNode {
			return x
		}
		if _, ok := sliceMethods[name]; ok && len(c.Args) == 0 {
			f := snake(name)
			if m := sliceMethods[name]; m != "" {
				f = m
			}
			return "c.a.nodes(c.a." + f + "(" + x + "))"
		}
		if name == "Pos" || name == "End" || name == "Text" && !isFile(xt) {
			return g.cx() + "." + snake(name) + "(" + x + ")"
		}
		if isFile(xt) && name != "Pos" {
			return fileAt(g) + ".file(" + x + ")." + snake(name) + "(" + strings.Join(as, ", ") + ")"
		}
		if strings.HasSuffix(name, "List") && len(c.Args) == 0 {
			return g.at() + "." + rawSnake(strings.TrimSuffix(name, "List")) + "s(" + x + ")"
		}
		if name == "Clone" {
			return g.cx() + ".clone_node(" + x + ")"
		}
		return g.at() + "." + snake(name) + "(" + strings.Join(append([]string{x}, as...), ", ") + ")"
	case cList:
		if name == "Pos" || name == "End" {
			return g.cx() + ".list_" + snake(name) + "(" + x + ")"
		}
		return g.at() + ".list_" + snake(name) + "(" + strings.Join(append([]string{x}, as...), ", ") + ")"
	case cSym:
		return g.at() + ".sym_" + snake(name) + "(" + strings.Join(append([]string{x}, as...), ", ") + ")"
	case cRange:
		if name == "Pos" || name == "End" {
			return x + "." + snake(name)
		}
	}
	if recvName(o) == "Builder" && o.Pkg().Path() == "strings" {
		switch name {
		case "WriteString":
			return x + ".push_str(" + as[0] + ")"
		case "WriteByte":
			return x + ".push_byte(" + as[0] + ")"
		case "WriteRune":
			return "push_rune(mut " + x + ", " + as[0] + ")"
		case "Grow":
			return x + ".reserve((" + as[0] + ").to_u64())"
		case "String":
			return "take_text(mut " + x + ")"
		}
	}
	if fi := fns[o]; fi != nil {
		as = g.withCtx(fi, as)
	}
	if checkMode && !isChecker(xt) && fns[o] != nil {
		as = append([]string{"mut c"}, as...)
	}
	return x + "." + snake(name) + "(" + strings.Join(as, ", ") + ")"
}

func (g *gen) paren2(s string) string {
	if strings.ContainsAny(s, " ") && !balanced(s) && !regexp.MustCompile(`^[\w.]+\(.*\)$`).MatchString(s) || strings.HasPrefix(s, "-") {
		return "(" + s + ")"
	}
	return s
}

func (g *gen) withCtx(fi *fnInfo, as []string) []string {
	if fi.decl.Recv != nil && astOwners[recvTypeName(info.TypeOf(fi.decl.Recv.List[0].Type))] {
		return as
	}
	if !g.emit {
		if fi.mutC {
			return append([]string{"mut " + g.at()}, as...)
		}
		if fi.useC {
			return append([]string{g.at()}, as...)
		}
		return as
	}
	if fi.mutC {
		return append([]string{"mut c"}, as...)
	}
	if fi.useC {
		return append([]string{"c"}, as...)
	}
	return as
}

func (g *gen) builtin(name string, c *ast.CallExpr) string {
	switch name {
	case "len":
		x := g.expr(c.Args[0])
		if l, ok := g.unNodes(x); ok {
			return g.at() + ".len(" + l + ").to_i32()"
		}
		if t := info.TypeOf(c.Args[0]); pooled(t) && g.rep(c.Args[0], x) == "list" {
			return "c.len(" + x + ").to_i32()"
		}
		return x + ".len().to_i32()"
	case "panic":
		return "unreachable(" + g.expr(c.Args[0]) + ")"
	case "min", "max":
		var xs []string
		for _, a := range c.Args {
			xs = append(xs, g.expr(a))
		}
		return "std.num." + name + "(" + strings.Join(xs, ", ") + ")"
	case "make", "new":
		return "[]"
	case "append":
		var xs []string
		for _, a := range c.Args[1:] {
			xs = append(xs, g.expr(a))
		}
		if c.Ellipsis != token.NoPos {
			return "concat(" + g.expr(c.Args[0]) + ", " + xs[0] + ")"
		}
		return "concat(" + g.expr(c.Args[0]) + ", [" + strings.Join(xs, ", ") + "])"
	case "delete":
		return "let _ = " + g.expr(c.Args[0]) + ".remove(" + g.expr(c.Args[1]) + ")"
	case "clear":
		return g.expr(c.Args[0]) + ".clear()"
	}
	var xs []string
	for _, a := range c.Args {
		xs = append(xs, g.expr(a))
	}
	return "TODO_" + name + "(" + strings.Join(xs, ", ") + ")"
}

// Factories that take the kind of the node, because several kinds share them.
var kindFactory = map[string]bool{"ForInOrOfStatement": true, "BindingPattern": true, "TypeAliasDeclaration": true, "ImportDeclaration": true}

var textFactory = map[string]bool{"NewIdentifier": true, "NewPrivateIdentifier": true, "NewStringLiteral": true, "NewNumericLiteral": true, "NewBigIntLiteral": true, "NewRegularExpressionLiteral": true, "NewNoSubstitutionTemplateLiteral": true, "NewTemplateHead": true, "NewTemplateMiddle": true, "NewTemplateTail": true, "NewJsxText": true, "NewSyntaxList": true}

func (g *gen) pkgCall(path, name string, o types.Object, c *ast.CallExpr) string {
	pkg := strings.TrimPrefix(path, modPath)
	as := g.args(c)
	if checkMode {
		if s := g.sequence(pkg, name, c, as); s != "" {
			return s
		}
		if n := snake(name); (pkg == "ast" || pkg == "scanner") && srcFns["Ast."+n] && !srcFns[n] {
			return g.at() + "." + n + "(" + strings.Join(as, ", ") + ")"
		}
	}
	switch pkg {
	case "ast":
		if len(c.Args) > 0 {
			k := cls(info.TypeOf(c.Args[0]))
			if k == cNode || k == cList || cls(sigParam(o, 0)) == cNode {
				return g.at() + "." + snake(name) + "(" + strings.Join(as, ", ") + ")"
			}
		}
		return snake(name) + "(" + strings.Join(as, ", ") + ")"
	case "core":
		switch name {
		case "IfElse":
			return "(if " + as[0] + " { " + as[1] + " } else { " + as[2] + " })"
		case "NewTextRange":
			return "TextRange.new(" + as[0] + ", " + as[1] + ")"
		case "UndefinedTextRange":
			return "TextRange.UNDEFINED"
		case "Some":
			return as[0] + ".any(" + as[1] + ")"
		case "Every":
			return as[0] + ".all(" + as[1] + ")"
		case "FirstOrNil", "LastOrNil":
			f := strings.ToLower(strings.TrimSuffix(name, "OrNil"))
			if l, ok := g.unNodes(as[0]); ok {
				return g.at() + "." + f + "(" + l + ")"
			}
			return f + "_or_nil(" + as[0] + ")"
		case "Coalesce":
			return "(if " + as[0] + ".nil() { " + as[1] + " } else { " + as[0] + " })"
		}
	case "strings":
		m := map[string]string{"HasPrefix": "starts_with", "HasSuffix": "ends_with", "Contains": "contains", "TrimSpace": "trim", "ReplaceAll": "replace", "Split": "split"}
		if v, ok := m[name]; ok {
			return as[0] + "." + v + "(" + strings.Join(as[1:], ", ") + ")"
		}
	case "slices":
		switch name {
		case "Contains":
			return as[0] + ".contains(" + as[1] + ")"
		case "Clone":
			return as[0] + ".to_vec()"
		case "Reverse":
			return as[0] + ".reverse()"
		}
	case "strconv":
		if name == "Itoa" {
			return "\"${" + as[0] + "}\""
		}
	case "fmt":
		if name == "Sprintf" {
			if tv := info.Types[c.Args[0]]; tv.Value != nil {
				f := constant.StringVal(tv.Value)
				i := 1
				out := regexp.MustCompile(`%[a-z]`).ReplaceAllStringFunc(quote(f), func(m string) string {
					if i < len(c.Args) {
						i++
						return "${" + g.expr(c.Args[i-1]) + "}"
					}
					return m
				})
				return out
			}
		}
	case "debug":
		if name == "Assert" {
			return "assert " + as[0]
		}
	}
	return snake(name) + "(" + strings.Join(func() []string {
		if fi := fns[o]; fi != nil {
			return g.withCtx(fi, as)
		}
		return as
	}(), ", ") + ")"
}

func sigParam(o types.Object, i int) types.Type {
	f, ok := o.(*types.Func)
	if !ok {
		return nil
	}
	s := f.Type().(*types.Signature)
	if i < s.Params().Len() {
		return s.Params().At(i).Type()
	}
	return nil
}

var _ = strconv.Itoa

func camel(s string) string {
	out := ""
	for _, p := range strings.Split(s, "_") {
		if p != "" {
			out += strings.ToUpper(p[:1]) + p[1:]
		}
	}
	return out
}

// fileAt is what knows the files of nodes: the checker, not its store.
func fileAt(g *gen) string {
	if checkMode {
		return "c"
	}
	return g.cx()
}
