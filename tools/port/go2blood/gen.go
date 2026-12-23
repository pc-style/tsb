package main

import (
	"fmt"
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"regexp"
	"strings"
)

func (g *gen) ctx() string {
	if !g.emit {
		return "Ast"
	}
	if g.pkg == "printer" && !(g.fn != nil && g.fn.mutC) {
		return "PrintContext"
	}
	return "EmitContext"
}

// Types that hold the store in a field named `a`; everything else takes it as a parameter.
var astOwners = map[string]bool{"Checker": true, "Parser": true, "Binder": true}

// at is the expression for the store in the current function.
func (g *gen) at() string {
	if g.emit {
		return "c.a"
	}
	if g.recv != nil && astOwners[recvTypeName(g.recv.Type())] {
		return snake(g.recv.Name()) + ".a"
	}
	if checkMode {
		return "c.a" // every function of the checker package gets the checker
	}
	return "a"
}

// cx is where the reading helpers live: the emit context, or the store itself.
func (g *gen) cx() string {
	if g.emit {
		return "c"
	}
	return g.at()
}

func recvTypeName(t types.Type) string {
	if p, ok := types.Unalias(t).(*types.Pointer); ok {
		t = p.Elem()
	}
	_, n := pkgOf(t)
	return n
}

type gen struct {
	emit     bool
	file     *ast.File
	pkg      string
	comments ast.CommentMap
	b        strings.Builder
	ind      int
	fn       *fnInfo
	sig      *types.Signature
	recv     types.Object
	u64      map[types.Object]bool
	posts    []ast.Stmt // post statements of enclosing for loops (nil entries for loops without one)
	inSwitch int
	tmp      int
	vecs     map[types.Object]bool // locals built up as Vec
	atoms    map[types.Object]bool // strings that are atoms
	header   bool                  // only the signature line
}

func (g *gen) w(f string, a ...any) {
	s := fmt.Sprintf(f, a...)
	g.b.WriteString(strings.Repeat("    ", g.ind))
	g.b.WriteString(s)
	g.b.WriteByte('\n')
}

func (g *gen) comment(n ast.Node, doc bool) {
	for _, cg := range g.comments[n] {
		if cg.Pos() > n.Pos() {
			continue
		}
		for _, c := range cg.List {
			t := c.Text
			if strings.HasPrefix(t, "//nolint") || strings.HasPrefix(t, "//go:") {
				continue
			}
			if strings.HasPrefix(t, "/*") {
				t = strings.TrimSuffix(strings.TrimPrefix(t, "/*"), "*/")
				for _, l := range strings.Split(t, "\n") {
					l = strings.TrimSpace(strings.TrimPrefix(strings.TrimSpace(l), "*"))
					if l != "" {
						g.w("// %s", l)
					}
				}
				continue
			}
			if doc {
				t = "/" + t
			}
			g.w("%s", strings.TrimRight(t, " "))
		}
	}
}

func (g *gen) genFile() string {
	g.b.WriteString("namespace ts\n")
	for _, d := range g.file.Decls {
		switch d := d.(type) {
		case *ast.FuncDecl:
			g.b.WriteByte('\n')
			g.funcDecl(d)
		case *ast.GenDecl:
			switch d.Tok {
			case token.TYPE:
				for _, s := range d.Specs {
					g.b.WriteByte('\n')
					g.comment(d, true)
					g.typeSpec(s.(*ast.TypeSpec))
				}
			case token.CONST:
				g.b.WriteByte('\n')
				g.comment(d, false)
				for _, s := range d.Specs {
					vs := s.(*ast.ValueSpec)
					for _, n := range vs.Names {
						if n.Name == "_" {
							continue
						}
						c := info.Defs[n].(*types.Const)
						cm := ""
						if vs.Comment != nil {
							cm = " // " + strings.TrimSpace(strings.TrimPrefix(vs.Comment.List[0].Text, "//"))
						}
						v := c.Val().ExactString()
						if c.Val().Kind() == constant.String {
							v = quote(constant.StringVal(c.Val()))
						}
						g.w("pub const %s: %s = %s%s", constName(c), tyName(c.Type(), false), v, cm)
					}
				}
			case token.VAR:
				g.b.WriteByte('\n')
				g.comment(d, false)
				for _, s := range d.Specs {
					vs := s.(*ast.ValueSpec)
					for i, n := range vs.Names {
						v := "TODO"
						if i < len(vs.Values) {
							v = g.expr(vs.Values[i])
						}
						g.w("pub const %s: %s = %s", upperSnake(n.Name), tyName(info.Defs[n].Type(), false), v)
					}
				}
			}
		}
	}
	return g.b.String()
}

func (g *gen) typeSpec(s *ast.TypeSpec) {
	t := info.Defs[s.Name].Type()
	switch u := s.Type.(type) {
	case *ast.StructType:
		g.w("pub struct %s {", typeIdent(s.Name.Name))
		g.ind++
		for _, f := range u.Fields.List {
			ft := info.TypeOf(f.Type)
			if isCtxType(ft) || isVisitorType(ft) {
				continue
			}
			cm := ""
			if f.Comment != nil {
				cm = " // " + strings.TrimSpace(strings.TrimPrefix(f.Comment.List[0].Text, "//"))
			}
			if f.Doc != nil {
				for _, c := range f.Doc.List {
					g.w("/%s", c.Text)
				}
			}
			if len(f.Names) == 0 {
				g.w("%s: %s%s", snake(tyName(ft, false)), tyName(ft, false), cm)
			}
			for _, n := range f.Names {
				ts := tyName(ft, false)
				if cls(ft) == cPtr {
					ts = "Option<" + ts + ">"
				}
				g.w("pub %s: %s%s", snake(n.Name), ts, cm)
			}
		}
		g.ind--
		g.w("}")
	default:
		g.w("pub type %s = %s", typeIdent(s.Name.Name), tyName(t.Underlying(), false))
	}
}

func (g *gen) funcDecl(d *ast.FuncDecl) {
	o := info.Defs[d.Name]
	g.fn = fns[o]
	g.sig = o.Type().(*types.Signature)
	g.u64 = map[types.Object]bool{}
	g.posts = nil
	g.recv = nil
	g.scan(d)
	if !g.header {
		g.comment(d, true)
	}
	var ps []string
	name := snake(d.Name.Name)
	ctxDone := false
	if astMethod(o) {
		name = "Ast." + name
	}
	if checkFree(o) {
		name = "Checker." + name
		m := ""
		for i := 0; i < g.sig.Params().Len(); i++ {
			if t := g.sig.Params().At(i).Type(); isChecker(t) || cls(t) == cFunc {
				m = "mut "
			}
		}
		ps = append(ps, m+"c: Checker")
		ctxDone = true
	}
	if d.Recv != nil && len(d.Recv.List) > 0 {
		rt := info.TypeOf(d.Recv.List[0].Type)
		tn := tyName(rt, false)
		if isCtxType(rt) {
			name = g.ctx() + "." + name
			if g.fn != nil && g.fn.mutC {
				ps = append(ps, "mut c: "+g.ctx())
			} else {
				ps = append(ps, "c: "+g.ctx())
			}
			ctxDone = true
		} else {
			if i := strings.IndexByte(tn, '<'); i >= 0 {
				tn = tn[:i]
			}
			name = tn + "." + name
			rn := "self_"
			if len(d.Recv.List[0].Names) > 0 {
				rn = snake(d.Recv.List[0].Names[0].Name)
				g.recv = info.Defs[d.Recv.List[0].Names[0]]
			}
			m := ""
			if _, ok := types.Unalias(rt).(*types.Pointer); ok {
				m = "mut "
			}
			ps = append(ps, m+rn+": "+tn)
			ctxDone = astOwners[tn]
			if checkMode && !ctxDone {
				ps = append(ps, "mut c: Checker")
				ctxDone = true
			}
		}
	}
	if !ctxDone && g.recv != nil && astOwners[recvTypeName(g.recv.Type())] {
	} else if !ctxDone && g.fn != nil && g.fn.useC {
		if !g.emit {
			m := ""
			if g.fn.mutC {
				m = "mut "
			}
			ps = append(ps, m+"a: Ast")
		} else if g.fn.mutC {
			ps = append(ps, "mut c: "+g.ctx())
		} else {
			ps = append(ps, "c: "+g.ctx())
		}
	}
	for _, f := range d.Type.Params.List {
		t := info.TypeOf(f.Type)
		if isCtxType(t) || isChecker(t) || isHoverOnly(t) {
			continue
		}
		ty := tyName(t, true)
		if isVisitorType(t) {
			ty = "VisitWith"
		}
		if _, ok := f.Type.(*ast.Ellipsis); ok {
			ty = tyName(info.Defs[f.Names[0]].Type(), true)
		}
		for _, n := range f.Names {
			m := ""
			if cls(t) == cStr && atomName(n.Name, false) {
				ty = "Atom"
			}
			if checkMode && ty == "[str]" && (n.Name == "texts" || strings.HasSuffix(n.Name, "Texts")) {
				ty = "List<Atom>" // the texts of a template literal type
			}
			if cls(t) == cPtr && ty == "std.bytes.Bytes" {
				m = "mut "
			}
			ps = append(ps, m+snake(n.Name)+": "+ty)
		}
	}
	ret := g.results(g.sig)
	if ret == " -> str" && atomName(d.Name.Name, true) {
		ret = " -> Atom"
	}
	tps := ""
	if d.Type.TypeParams != nil {
		var xs []string
		for _, f := range d.Type.TypeParams.List {
			for _, n := range f.Names {
				xs = append(xs, n.Name)
			}
		}
		tps = "<" + strings.Join(xs, ", ") + ">"
	}
	if d.Body == nil {
		g.w("pub fn %s%s(%s)%s", name, tps, strings.Join(ps, ", "), ret)
		return
	}
	g.w("pub fn %s%s(%s)%s {", name, tps, strings.Join(ps, ", "), ret)
	if g.header {
		return
	}
	g.ind++
	if d.Type.Results != nil {
		for _, f := range d.Type.Results.List {
			for _, n := range f.Names {
				if n.Name != "_" {
					t := info.TypeOf(f.Type)
					g.w("let %s: %s = %s", snake(n.Name), tyName(t, false), zero(t))
				}
			}
		}
	}
	g.shadowAssigned(d)
	g.stmts(d.Body.List, true)
	g.ind--
	g.w("}")
}

// shadowAssigned declares a local for each parameter the body assigns: a Blood parameter is read-only.
func (g *gen) shadowAssigned(d *ast.FuncDecl) {
	params := map[types.Object]bool{}
	for _, f := range d.Type.Params.List {
		for _, n := range f.Names {
			params[info.Defs[n]] = true
		}
	}
	done := map[types.Object]bool{}
	mark := func(e ast.Expr) {
		id, ok := e.(*ast.Ident)
		if !ok {
			return
		}
		o := info.Uses[id]
		if o == nil || !params[o] || done[o] || isCtxType(o.Type()) {
			return
		}
		done[o] = true
		x := snake(o.Name())
		if _, ok := o.Type().Underlying().(*types.Slice); ok {
			x += " = " + x + ".to_vec()"
		} else if t := tyName(o.Type(), true); t == "view str" {
			x += ": view str = " + x
		} else {
			x += " = " + x
		}
		g.w("let %s", x)
	}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.AssignStmt:
			for _, l := range n.Lhs {
				mark(l)
			}
		case *ast.IncDecStmt:
			mark(n.X)
		case *ast.RangeStmt:
			if n.Tok == token.ASSIGN {
				mark(n.Key)
				mark(n.Value)
			}
		}
		return true
	})
}

func (g *gen) results(s *types.Signature) string {
	switch s.Results().Len() {
	case 0:
		return ""
	case 1:
		t := s.Results().At(0).Type()
		if cls(t) == cPtr {
			if tyName(t, false) == "Msg" {
				return " -> Msg"
			}
			return " -> Option<" + tyName(t, false) + ">"
		}
		return " -> " + tyName(t, false)
	}
	return " -> " + tyName(s.Results(), false)
}

// ---------- statements ----------

func (g *gen) stmts(l []ast.Stmt, tail bool) {
	for i, s := range l {
		g.stmt(s, tail && i == len(l)-1)
	}
}

func terminates(l []ast.Stmt) bool {
	if len(l) == 0 {
		return false
	}
	switch s := l[len(l)-1].(type) {
	case *ast.ReturnStmt:
		return true
	case *ast.ExprStmt:
		if c, ok := s.X.(*ast.CallExpr); ok {
			if id, ok := c.Fun.(*ast.Ident); ok && id.Name == "panic" {
				return true
			}
		}
	case *ast.IfStmt:
		if s.Else == nil || !terminates(s.Body.List) {
			return false
		}
		switch e := s.Else.(type) {
		case *ast.BlockStmt:
			return terminates(e.List)
		case *ast.IfStmt:
			return terminates([]ast.Stmt{e})
		}
	case *ast.SwitchStmt:
		return switchTerminates(s)
	case *ast.BlockStmt:
		return terminates(s.List)
	}
	return false
}

func switchTerminates(s *ast.SwitchStmt) bool {
	def := false
	for _, c := range s.Body.List {
		cc := c.(*ast.CaseClause)
		if cc.List == nil {
			def = true
		}
		if !terminates(cc.Body) {
			return false
		}
	}
	return def
}

func (g *gen) retExprs(rs []ast.Expr) string {
	if len(rs) == 0 {
		if g.sig != nil && g.sig.Results().Len() > 0 && g.sig.Results().At(0).Name() != "" {
			var xs []string
			for i := 0; i < g.sig.Results().Len(); i++ {
				xs = append(xs, snake(g.sig.Results().At(i).Name()))
			}
			if len(xs) == 1 {
				return xs[0]
			}
			return "(" + strings.Join(xs, ", ") + ")"
		}
		return ""
	}
	var xs []string
	for i, r := range rs {
		var t types.Type
		if g.sig != nil && g.sig.Results().Len() == len(rs) {
			t = g.sig.Results().At(i).Type()
		}
		x := g.exprT(r, t)
		if t != nil && pooled(t) {
			x = g.asList(r)
		} else if checkMode && t != nil && cls(t) == cStr && g.fn != nil && len(rs) == 1 && atomName(g.fn.decl.Name.Name, true) {
			x = g.atom(r)
		}
		if t != nil && cls(t) == cPtr && !isNil(r) {
			if _, ok := ast.Unparen(r).(*ast.UnaryExpr); ok {
				x = ".Some(" + x + ")"
			}
		}
		xs = append(xs, x)
	}
	if len(xs) == 1 {
		return xs[0]
	}
	return "(" + strings.Join(xs, ", ") + ")"
}

func isNil(e ast.Expr) bool {
	id, ok := ast.Unparen(e).(*ast.Ident)
	return ok && id.Name == "nil" && info.Uses[id] != nil && info.Uses[id].Pkg() == nil
}

func (g *gen) stmt(s ast.Stmt, tail bool) {
	g.comment(s, false)
	switch s := s.(type) {
	case *ast.ReturnStmt:
		x := g.retExprs(s.Results)
		if tail {
			if x != "" {
				g.w("%s", x)
			}
			return
		}
		g.w("%s", strings.TrimSpace("return "+x))
	case *ast.ExprStmt:
		x := g.expr(s.X)
		if s := g.eachChild(s.X); s != "" {
			for _, l := range strings.Split(s, "\n") {
				g.w("%s", l)
			}
			return
		}
		if checkMode && strings.HasPrefix(x, "unreachable(") {
			x = strings.Replace(x, "unreachable(", "unreachable<()>(", 1)
		} else if checkMode && tail && info.TypeOf(s.X) != nil {
			if t, ok := info.TypeOf(s.X).(*types.Tuple); !ok || t.Len() > 0 {
				x = "let _ = " + x
			}
		}
		g.w("%s", x)
		if tail && strings.HasPrefix(x, "unreachable") && g.sig != nil && g.sig.Results().Len() > 0 {
			g.w("%s", zeroTuple(g.sig.Results()))
		}
	case *ast.IncDecStmt:
		op := "+= 1"
		if s.Tok == token.DEC {
			op = "-= 1"
		}
		g.w("%s %s", g.lhs(s.X), op)
	case *ast.AssignStmt:
		g.assign(s)
	case *ast.DeclStmt:
		d := s.Decl.(*ast.GenDecl)
		for _, sp := range d.Specs {
			vs, ok := sp.(*ast.ValueSpec)
			if !ok {
				g.w("// TODO: local type")
				continue
			}
			for i, n := range vs.Names {
				t := info.Defs[n].Type()
				v := zero(t)
				ty := tyName(t, false)
				if i < len(vs.Values) {
					v = g.exprT(vs.Values[i], t)
				}
				if pooled(t) && g.vecs[info.Defs[n]] {
					ty = "Vec<" + strings.TrimPrefix(ty, "List<")
					v = "[]"
					if i < len(vs.Values) {
						v = g.asVec(vs.Values[i])
					}
				}
				if g.atoms[info.Defs[n]] {
					ty, v = "Atom", "Atom { i: 0 }"
				}
				if cls(t) == cPtr {
					ty = "Option<" + ty + ">"
				}
				g.w("let %s: %s = %s", snake(n.Name), ty, v)
			}
		}
	case *ast.BlockStmt:
		g.w("{")
		g.ind++
		g.stmts(s.List, tail)
		g.ind--
		g.w("}")
	case *ast.IfStmt:
		g.ifStmt(s, tail, "")
	case *ast.SwitchStmt:
		g.switchStmt(s, tail)
	case *ast.ForStmt:
		g.forStmt(s)
	case *ast.RangeStmt:
		g.rangeStmt(s)
	case *ast.BranchStmt:
		switch s.Tok {
		case token.CONTINUE:
			if s.Label != nil {
				g.w("// TODO label %s", s.Label.Name)
			}
			if len(g.posts) > 0 && g.posts[len(g.posts)-1] != nil {
				g.stmt(g.posts[len(g.posts)-1], false)
			}
			g.w("continue")
		case token.BREAK:
			if s.Label != nil {
				g.w("// TODO label %s", s.Label.Name)
				g.w("break")
			} else if g.inSwitch > 0 {
				g.w("// TODO break: leaves the match here")
			} else {
				g.w("break")
			}
		default:
			g.w("// TODO %s", s.Tok)
		}
	case *ast.DeferStmt:
		g.w("defer %s", g.expr(s.Call))
	case *ast.LabeledStmt:
		g.w("// TODO label %s:", s.Label.Name)
		g.stmt(s.Stmt, false)
	case *ast.EmptyStmt:
	default:
		g.w("// TODO stmt %T", s)
	}
}

func zeroTuple(t *types.Tuple) string {
	var xs []string
	for i := 0; i < t.Len(); i++ {
		xs = append(xs, zero(t.At(i).Type()))
	}
	if len(xs) == 1 {
		return xs[0]
	}
	return "(" + strings.Join(xs, ", ") + ")"
}

func (g *gen) lhs(e ast.Expr) string { return g.expr(e) }

func (g *gen) nodeField(e ast.Expr) (base string, field string, list bool, ok bool) {
	s, is := ast.Unparen(e).(*ast.SelectorExpr)
	if !is {
		return
	}
	switch cls(info.TypeOf(s.X)) {
	case cNode:
		return g.expr(s.X), snake(s.Sel.Name), false, true
	case cList:
		return g.expr(s.X), snake(s.Sel.Name), true, true
	}
	return
}

func (g *gen) assign(s *ast.AssignStmt) {
	if len(s.Lhs) == 1 && len(s.Rhs) == 1 {
		l, r := s.Lhs[0], s.Rhs[0]
		lt := info.TypeOf(l)
		if id, ok := l.(*ast.Ident); ok && id.Name == "_" {
			g.w("let _ = %s", g.expr(r))
			return
		}
		if g.checkAssign(l, s.Tok, r) {
			return
		}
		if base, f, list, ok := g.nodeField(l); ok {
			get, set := g.at()+"."+f, g.at()+".set_"+f
			switch {
			case f == "flags" && !list:
				get, set = g.at()+".node_flags", g.at()+".set_flags"
			case f == "loc" && !list:
				get, set = g.cx()+".loc", g.cx()+".set_loc"
			case f == "loc":
				get, set = g.cx()+".list_loc", g.cx()+".set_list_loc"
			case list:
				get, set = g.at()+".list_"+f, g.at()+".set_list_"+f
			}
			v := g.exprT(r, lt)
			switch s.Tok {
			case token.OR_ASSIGN:
				v = fmt.Sprintf("%s(%s) | %s", get, base, v)
			case token.AND_ASSIGN:
				v = fmt.Sprintf("%s(%s) & %s", get, base, v)
			case token.AND_NOT_ASSIGN:
				v = fmt.Sprintf("%s(%s) & ~%s", get, base, v)
			}
			g.w("%s(%s, %s)", set, base, v)
			return
		}
		if c, ok := ast.Unparen(r).(*ast.CallExpr); ok {
			if id, ok := c.Fun.(*ast.Ident); ok && id.Name == "append" && info.Uses[id].Pkg() == nil {
				ls := g.expr(l)
				if checkMode && pooled(lt) && g.expr(c.Args[0]) != ls {
					kw := ""
					if s.Tok == token.DEFINE {
						kw = "let "
					}
					g.w("%s%s = %s", kw, ls, g.asVec(c.Args[0]))
				} else if s.Tok == token.DEFINE || g.expr(c.Args[0]) != ls {
					if s.Tok == token.DEFINE {
						g.w("let %s = %s", ls, g.owned(c.Args[0]))
					} else {
						g.w("%s = %s", ls, g.owned(c.Args[0]))
					}
				}
				for _, a := range c.Args[1:] {
					if c.Ellipsis != token.NoPos {
						g.w("push_all(mut %s, %s)", ls, g.expr(a))
					} else {
						g.w("%s.push(%s)", ls, g.expr(a))
					}
				}
				return
			}
		}
		switch s.Tok {
		case token.DEFINE:
			ann := ""
			if cls(lt) == cInt {
				if tv, ok := info.Types[r]; ok && tv.Value != nil {
					ann = ": " + tyName(lt, false)
				}
			}
			if cls(lt) == cStr {
				if tv, ok := info.Types[r]; ok && tv.Value != nil {
					ann = ": str"
				}
			}
			v := g.exprT(r, lt)
			if checkMode {
				o := info.Defs[l.(*ast.Ident)]
				if g.atoms[o] {
					ann, v = "", g.atom(r)
				}
				if pooled(lt) && g.vecs[o] {
					v = g.asVec(r)
					if v == "[]" {
						ann = ": Vec<" + strings.TrimPrefix(tyName(lt, false), "List<")
					}
				} else if pooled(lt) {
					v = g.asList(r)
				}
			}
			g.w("let %s%s = %s", snake(l.(*ast.Ident).Name), ann, v)
		case token.AND_NOT_ASSIGN:
			g.w("%s &= ~%s", g.lhs(l), g.paren(r))
		default:
			if s.Tok == token.ADD_ASSIGN && cls(lt) == cStr {
				g.w("%s.push(%s)", g.lhs(l), g.expr(r))
				return
			}
			if ix, ok := l.(*ast.IndexExpr); ok && cls(info.TypeOf(ix.X)) == cMap {
				if mt, ok := types.Unalias(info.TypeOf(ix.X)).Underlying().(*types.Map); ok {
					if st, ok := mt.Elem().Underlying().(*types.Struct); ok && st.NumFields() == 0 {
						g.w("%s.insert(%s)", g.expr(ix.X), g.expr(ix.Index))
						return
					}
				}
				g.w("%s.insert(%s, %s)", g.expr(ix.X), g.expr(ix.Index), g.exprT(r, lt))
				return
			}
			v := g.exprT(r, lt)
			if checkMode && s.Tok == token.ASSIGN {
				if pooled(lt) {
					if g.rep(l, "") == "vec" {
						v = g.asVec(r)
					} else {
						v = g.asList(r)
					}
				} else if g.isAtom(l) {
					v = g.atom(r)
				}
			}
			g.w("%s %s %s", g.lhs(l), s.Tok, v)
		}
		return
	}
	// multiple
	allNew := s.Tok == token.DEFINE
	var ls []string
	for _, l := range s.Lhs {
		if id, ok := l.(*ast.Ident); ok {
			if id.Name == "_" {
				ls = append(ls, "_")
				continue
			}
			if s.Tok == token.DEFINE && info.Defs[id] == nil {
				allNew = false
			}
		}
		ls = append(ls, g.expr(l))
	}
	if len(s.Rhs) == len(s.Lhs) {
		if allNew {
			for i := range ls {
				g.w("let %s = %s", ls[i], g.exprT(s.Rhs[i], info.TypeOf(s.Lhs[i])))
			}
			return
		}
		var rs []string
		for i, r := range s.Rhs {
			rs = append(rs, g.exprT(r, info.TypeOf(s.Lhs[i])))
		}
		g.multi(s, ls, "("+strings.Join(rs, ", ")+")")
		return
	}
	r := g.commaOk(s.Rhs[0])
	if r == "" {
		r = g.expr(s.Rhs[0])
	}
	if allNew {
		g.w("let (%s) = %s", strings.Join(ls, ", "), r)
		return
	}
	g.multi(s, ls, r)
}

func (g *gen) commaOk(e ast.Expr) string {
	if ix, ok := ast.Unparen(e).(*ast.IndexExpr); ok && cls(info.TypeOf(ix.X)) == cMap {
		return fmt.Sprintf("lookup_ok(%s, %s)", g.expr(ix.X), g.expr(ix.Index))
	}
	return ""
}

func (g *gen) multi(s *ast.AssignStmt, ls []string, r string) {
	g.tmp++
	var ts, as []string
	for i, l := range ls {
		if l == "_" {
			ts = append(ts, "_")
			continue
		}
		t := fmt.Sprintf("t%d_%d", g.tmp, i)
		if id, ok := s.Lhs[i].(*ast.Ident); ok && s.Tok == token.DEFINE && info.Defs[id] != nil {
			ts = append(ts, l)
			continue
		}
		ts = append(ts, t)
		as = append(as, l+" = "+t)
	}
	g.w("let (%s) = %s", strings.Join(ts, ", "), r)
	for _, a := range as {
		g.w("%s", a)
	}
}

func (g *gen) body(l []ast.Stmt, tail bool) {
	g.ind++
	g.stmts(l, tail)
	g.ind--
}

func (g *gen) ifStmt(s *ast.IfStmt, tail bool, prefix string) {
	term := tail && s.Else != nil && terminates([]ast.Stmt{s})
	cond := ""
	if s.Init != nil {
		// v, ok := m[k]; ok
		if a, ok := s.Init.(*ast.AssignStmt); ok && len(a.Lhs) == 2 && len(a.Rhs) == 1 {
			if ix, ok := ast.Unparen(a.Rhs[0]).(*ast.IndexExpr); ok && cls(info.TypeOf(ix.X)) == cMap {
				okn := a.Lhs[1].(*ast.Ident).Name
				v := "_"
				if id := a.Lhs[0].(*ast.Ident); id.Name != "_" {
					v = snake(id.Name)
				}
				m, k := g.expr(ix.X), g.expr(ix.Index)
				rest := g.expr(s.Cond)
				if g.cache(ix.X) && prefix == "" {
					got := m + ".get(" + g.key(ix.Index) + ")"
					if v != "_" {
						g.w("let %s = %s", v, g.cacheRead(ix))
						got = v + ".i"
						if c := cls(types.Unalias(info.TypeOf(ix.X)).Underlying().(*types.Map).Elem()); c != cNode && c != cSym && c != cHandle && c != cSlice {
							got = v
						}
					}
					cond = regexp.MustCompile("\\b"+okn+"\\b").ReplaceAllString(rest, got+" != 0")
					cond = strings.ReplaceAll(cond, "!"+got+" != 0", got+" == 0")
				} else
				if rest == okn {
					cond = fmt.Sprintf("%s.get_view(%s) is .Some(%s)", m, k, v)
				} else if rest == "!"+okn {
					cond = fmt.Sprintf("!%s.contains(%s)", m, k)
				} else if strings.HasPrefix(rest, okn+" && ") {
					cond = fmt.Sprintf("%s.get_view(%s) is .Some(%s) && %s", m, k, v, rest[len(okn)+4:])
				}
			}
		}
		if cond == "" {
			if prefix != "" {
				// else-if with an init statement: nest
				g.w("%s{", prefix)
				g.ind++
				g.stmt(s.Init, false)
				n := *s
				n.Init = nil
				g.ifStmt(&n, tail, "")
				g.ind--
				g.w("}")
				return
			}
			g.stmt(s.Init, false)
		}
	}
	if cond == "" {
		cond = g.expr(s.Cond)
	}
	g.w("%sif %s {", prefix, stripParens(cond))
	g.body(s.Body.List, term)
	switch e := s.Else.(type) {
	case nil:
		g.w("}")
	case *ast.BlockStmt:
		g.w("} else {")
		g.body(e.List, term)
		g.w("}")
	case *ast.IfStmt:
		if e.Init != nil {
			g.w("} else {")
			g.ind++
			g.ifStmt(e, term, "")
			g.ind--
			g.w("}")
			return
		}
		g.ifStmt(e, term, "} else ")
	}
}

func stripParens(s string) string { return s }

func (g *gen) switchStmt(s *ast.SwitchStmt, tail bool) {
	term := tail && switchTerminates(s)
	if s.Init != nil {
		g.stmt(s.Init, false)
	}
	g.inSwitch++
	defer func() { g.inSwitch-- }()
	useMatch := s.Tag != nil && (cls(info.TypeOf(s.Tag)) == cKind || isEnumLike(info.TypeOf(s.Tag)))
	for _, c := range s.Body.List {
		cc := c.(*ast.CaseClause)
		for _, x := range cc.List {
			if tv := info.Types[x]; tv.Value == nil {
				useMatch = false
			}
		}
	}
	if useMatch {
		g.w("match %s {", g.expr(s.Tag))
		g.ind++
		hasDef := false
		var def *ast.CaseClause
		emit := func(cc *ast.CaseClause, pat string) {
			dropBreak(cc)
			g.comment(cc, false)
			if len(cc.Body) == 1 && (term || len(cc.Body) == 1) {
				if r, ok := cc.Body[0].(*ast.ReturnStmt); ok && term {
					g.w("%s => %s,", pat, g.retExprs(r.Results))
					return
				}
				if x, ok := cc.Body[0].(*ast.ExprStmt); ok && len(g.comments[x]) == 0 {
					e := g.expr(x.X)
					if !strings.HasPrefix(e, "unreachable(") || !term {
						g.w("%s => %s,", pat, e)
						return
					}
				}
			}
			if len(cc.Body) == 0 {
				g.w("%s => {}", pat)
				return
			}
			g.w("%s => {", pat)
			g.body(cc.Body, term)
			g.w("}")
		}
		for _, c := range s.Body.List {
			cc := c.(*ast.CaseClause)
			if cc.List == nil {
				hasDef = true
				def = cc
				continue
			}
			var xs []string
			for _, x := range cc.List {
				xs = append(xs, g.pat(x))
			}
			emit(cc, wrapPat(xs, g.ind))
		}
		if hasDef {
			emit(def, "_")
		} else {
			g.w("_ => {}")
		}
		g.ind--
		g.w("}")
		return
	}
	// if chain
	tag := ""
	if s.Tag != nil {
		tag = g.expr(s.Tag)
		if strings.ContainsAny(tag, "(") {
			g.tmp++
			t := fmt.Sprintf("tag%d", g.tmp)
			ann := ""
			if cls(info.TypeOf(s.Tag)) == cStr {
				ann = ": view str"
			}
			g.w("let %s%s = %s", t, ann, tag)
			tag = t
		}
	}
	first := true
	var def *ast.CaseClause
	open := false
	for _, c := range s.Body.List {
		cc := c.(*ast.CaseClause)
		dropBreak(cc)
		if cc.List == nil {
			def = cc
			continue
		}
		var xs []string
		for _, x := range cc.List {
			e := g.expr(x)
			if tag != "" {
				e = tag + " == " + e
			} else if len(cc.List) > 1 {
				e = g.paren(x)
			}
			xs = append(xs, e)
		}
		p := "} else "
		if first {
			p = ""
		}
		first = false
		open = true
		g.w("%sif %s {", p, strings.Join(xs, " || "))
		g.ind++
		g.comment(cc, false)
		g.ind--
		g.body(cc.Body, term)
	}
	if def != nil {
		if open {
			g.w("} else {")
		} else {
			g.w("{")
		}
		g.body(def.Body, term)
	}
	g.w("}")
}

func wrapPat(xs []string, ind int) string {
	line := ""
	var out []string
	for i, x := range xs {
		if i > 0 {
			x = "| " + x
		}
		if len(line)+len(x)+ind*4 > 112 {
			out = append(out, line)
			line = "    " + x
			continue
		}
		if line == "" {
			line = x
		} else {
			line += " " + x
		}
	}
	out = append(out, line)
	return strings.Join(out, "\n"+strings.Repeat("    ", ind))
}

func isEnumLike(t types.Type) bool {
	n, ok := types.Unalias(t).(*types.Named)
	if !ok {
		return false
	}
	_, name := pkgOf(n)
	b, ok := n.Underlying().(*types.Basic)
	return ok && b.Info()&types.IsInteger != 0 && !isFlagType(name)
}

func (g *gen) pat(e ast.Expr) string {
	s := g.expr(e)
	if i := strings.LastIndexByte(s, '.'); i > 0 && regexp.MustCompile(`^[A-Z]\w*\.[A-Z]\w*$`).MatchString(s) {
		return s[i:]
	}
	return s
}

func (g *gen) forStmt(s *ast.ForStmt) {
	old := g.inSwitch
	g.inSwitch = 0
	defer func() { g.inSwitch = old }()
	if s.Init != nil {
		g.stmt(s.Init, false)
	}
	cond := "true"
	if s.Cond != nil {
		cond = g.expr(s.Cond)
	}
	g.posts = append(g.posts, s.Post)
	g.w("while %s {", cond)
	g.body(s.Body.List, false)
	if s.Post != nil {
		g.ind++
		g.stmt(s.Post, false)
		g.ind--
	}
	g.w("}")
	g.posts = g.posts[:len(g.posts)-1]
}

func (g *gen) rangeStmt(s *ast.RangeStmt) {
	old := g.inSwitch
	g.inSwitch = 0
	defer func() { g.inSwitch = old }()
	g.posts = append(g.posts, nil)
	defer func() { g.posts = g.posts[:len(g.posts)-1] }()
	name := func(e ast.Expr) string {
		if e == nil {
			return ""
		}
		if id, ok := e.(*ast.Ident); ok {
			if id.Name == "_" {
				return ""
			}
			return snake(id.Name)
		}
		return "TODO"
	}
	k, v := name(s.Key), name(s.Value)
	xt := info.TypeOf(s.X)
	x := g.expr(s.X)
	switch cls(xt) {
	case cInt:
		if k == "" {
			k = "_"
		}
		g.w("for %s in 0..%s {", k, x)
	case cSlice:
		if l, ok := g.unNodes(x); ok {
			g.tmp++
			t := fmt.Sprintf("list%d", g.tmp)
			if regexp.MustCompile(`^\w+$`).MatchString(l) {
				t = l
			} else {
				g.w("let %s = %s", t, l)
			}
			if k == "" {
				k = fmt.Sprintf("i%d", g.tmp)
			} else if id, ok := s.Key.(*ast.Ident); ok && info.Defs[id] != nil {
				g.u64[info.Defs[id]] = true
			}
			g.w("for %s in 0..%s.len(%s) {", k, g.at(), t)
			if v != "" {
				g.w("    let %s = %s.at(%s, %s)", v, g.at(), t, k)
			}
			break
		}
		if pooled(xt) && g.rep(s.X, x) == "list" {
			g.tmp++
			t := x
			if !regexp.MustCompile(`^\w+$`).MatchString(x) {
				t = fmt.Sprintf("list%d", g.tmp)
				g.w("let %s = %s", t, x)
			}
			if k == "" {
				k = fmt.Sprintf("i%d", g.tmp)
			} else if id, ok := s.Key.(*ast.Ident); ok && info.Defs[id] != nil {
				g.u64[info.Defs[id]] = true
			}
			g.w("for %s in 0..c.len(%s) {", k, t)
			if v != "" {
				g.w("    let %s = c.at(%s, %s)", v, t, k)
			}
			break
		}
		if k == "" {
			if v == "" {
				v = "_"
			}
			g.w("for %s in %s {", v, x)
		} else {
			if strings.ContainsAny(x, "(") {
				g.tmp++
				t := fmt.Sprintf("xs%d", g.tmp)
				g.w("let %s = %s", t, x)
				x = t
			}
			if id, ok := s.Key.(*ast.Ident); ok && info.Defs[id] != nil {
				g.u64[info.Defs[id]] = true
			}
			g.w("for %s in 0..%s.len() {", k, x)
			if v != "" {
				g.w("    let %s = %s[%s]", v, x, k)
			}
		}
	case cStr:
		g.w("for %s in %s.chars() { // TODO index %s", v, x, k)
	case cMap:
		g.w("for (%s, %s) in %s.entries() {", k, v, x)
	default:
		n := v
		if n == "" {
			n = k
		}
		if n == "" {
			n = "_"
		}
		g.w("for %s in %s {", n, x)
	}
	g.body(s.Body.List, false)
	g.w("}")
}

func dropBreak(cc *ast.CaseClause) {
	if n := len(cc.Body); n > 0 {
		if b, ok := cc.Body[n-1].(*ast.BranchStmt); ok && b.Tok == token.BREAK && b.Label == nil {
			cc.Body = cc.Body[:n-1]
		}
	}
}

// astMethod says whether a function of the reference's ast package becomes a method of `Ast`.
func astMethod(o types.Object) bool {
	return pkgShort(o) == "ast" && recvName(o) == "" && (cls(sigParam(o, 0)) == cNode || cls(sigParam(o, 0)) == cList || cls(sigParam(o, 0)) == cSym)
}

// stubOf is the stub for one function of the checker, if other files may call it.
func (g *gen) stubOf(d *ast.FuncDecl, file string) stub {
	o := info.Defs[d.Name]
	sig := o.Type().(*types.Signature)
	if d.Type.TypeParams != nil || d.Name.Name == "_" || d.Name.Name == "init" {
		return stub{}
	}
	if r := sig.Recv(); r != nil && !isChecker(r.Type()) {
		return stub{}
	}
	line := signatureLine(g, d)
	if strings.Contains(line, "TODO") {
		return stub{}
	}
	name := regexp.MustCompile(`fn (Checker\.\w+)`).FindStringSubmatch(line)
	if name == nil {
		return stub{}
	}
	return stub{name[1], line, file, d.Name.IsExported()}
}
