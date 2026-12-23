package checker

import (
	"bufio"
	"fmt"
	"sort"
	"strings"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/diagnostics"
)

type symDump struct {
	c    *Checker
	w    *bufio.Writer
	root string
}

func (d *symDump) file(f *ast.SourceFile) string {
	return strings.TrimPrefix(string(f.FileName()), d.root)
}

func (d *symDump) name(s string) string {
	if strings.HasPrefix(s, "\xFE#") {
		return "#"
	}
	if strings.HasPrefix(s, "\xFE@") {
		return "@"
	}
	s = strings.ReplaceAll(s, d.root, "")
	s = strings.ReplaceAll(s, "\n", "\\n")
	s = strings.ReplaceAll(s, "\r", "\\r")
	return strings.ReplaceAll(s, "\xFE", "__")
}

func (d *symDump) at(n *ast.Node) string {
	if n == nil {
		return "-"
	}
	f := ast.GetSourceFileOfNode(n)
	if f == nil {
		return "?"
	}
	return fmt.Sprintf("%s:%d", d.file(f), n.Pos())
}

func (d *symDump) sym(s *ast.Symbol) string {
	if s == nil {
		return "nil"
	}
	loc := "-"
	if len(s.Declarations()) > 0 {
		loc = d.at(s.Declarations()[0])
	}
	return fmt.Sprintf("%s|%x|%s|%d", d.name(s.Name()), uint32(s.Flags()), loc, len(s.Declarations()))
}

func (d *symDump) diags(tag string) {
	for _, g := range d.c.diagnostics.GetDiagnostics() {
		d.diag(tag, g)
	}
}

func (d *symDump) diag(tag string, g *ast.Diagnostic) {
	f := "-"
	if g.File() != nil {
		f = d.file(g.File())
	}
	args := []string{}
	for _, a := range g.MessageArgs() {
		args = append(args, d.name(a))
	}
	fmt.Fprintf(d.w, "%s %d %s:%d-%d [%s]\n", tag, g.Code(), f, g.Pos(), g.End(), strings.Join(args, "\x1f"))
	for _, m := range g.MessageChain() {
		d.diag(tag+">", m)
	}
	for _, m := range g.RelatedInformation() {
		d.diag(tag+"~", m)
	}
}

func (d *symDump) list(l []*ast.Symbol) string {
	parts := []string{}
	for _, s := range l {
		parts = append(parts, d.sym(s))
	}
	return "[" + strings.Join(parts, " , ") + "]"
}

func (d *symDump) walk(n *ast.Node, f func(*ast.Node)) {
	f(n)
	n.ForEachChild(func(ch *ast.Node) bool { d.walk(ch, f); return false })
}

// SymDump prints what the checker's symbol functions answer for a program. run.sh puts this file into the checker package,
// because most of those functions are private. Each line starts with what it holds:
//
//	T    how many types a new checker has made
//	A    an alias, its target, the next alias on the way (i), what makes it type-only (t) and its flags (f)
//	X    a module and what `export =` makes of it; X. is one export; Q is the module's qualified name
//	C    a symbol seen from a node: whether it needs qualification (n), its name chains, and its containers (c)
//	N    an identifier looked up as a value (v), a type (t) and a namespace (n)
//	V    whether a symbol is accessible from a node, with the names and aliases that the answer holds
//	D?   the diagnostics so far: after I creating the checker, and after the A, C, N and V lines
//
// A symbol prints as name|flags|first declaration|number of declarations.
func SymDump(c *Checker, root string, w *bufio.Writer) {
	d := &symDump{c, w, root}
	fmt.Fprintf(w, "T %d\n", c.TypeCount)
	d.diags("DI")
	var nodes []*ast.Node
	seen := map[*ast.Symbol]bool{}
	var files []*ast.SourceFile
	for _, f := range c.program.SourceFiles() {
		if !strings.HasPrefix(string(f.FileName()), "bundled:") {
			files = append(files, f)
		}
	}
	for _, f := range files {
		d.walk(f.AsNode(), func(n *ast.Node) {
			if n.Symbol() != nil {
				nodes = append(nodes, n)
			}
		})
	}
	for _, n := range nodes {
		s := c.getSymbolOfDeclaration(n)
		if s.Flags()&ast.SymbolFlagsAlias == 0 || seen[s] {
			continue
		}
		seen[s] = true
		fmt.Fprintf(w, "A %s -> %s", d.sym(s), d.sym(c.resolveAlias(s)))
		fmt.Fprintf(w, " i=%s", d.sym(c.getImmediateAliasedSymbol(s)))
		fmt.Fprintf(w, " t=%s f=%x\n", d.at(c.getTypeOnlyAliasDeclaration(s)), uint32(c.getSymbolFlags(s)))
	}
	for _, n := range nodes {
		if !ast.IsSourceFile(n) && !ast.IsModuleDeclaration(n) {
			continue
		}
		s := c.getSymbolOfDeclaration(n)
		if seen[s] {
			continue
		}
		seen[s] = true
		r := c.resolveExternalModuleSymbol(s, false)
		fmt.Fprintf(w, "X %s = %s\n", d.sym(s), d.sym(r))
		for name, e := range c.getExportsOfSymbol(s).All() {
			fmt.Fprintf(w, "X. %s %s\n", d.name(name), d.sym(e))
		}
		if len(s.Declarations()) > 0 {
			fmt.Fprintf(w, "Q %s\n", d.name(c.getFullyQualifiedName(s, nil)))
		}
	}
	d.diags("DA")
	w.Flush()
	count := 0
	done := map[*ast.Symbol]bool{}
	for _, n := range nodes {
		s := c.getSymbolOfDeclaration(n)
		if done[s] || count >= 60 || ast.IsSourceFile(n) {
			continue
		}
		done[s] = true
		count++
		for i := 0; i < len(files) && i < 4; i++ {
			d.chains(s, files[i].AsNode())
		}
		d.chains(s, nodes[(count*7)%len(nodes)])
	}
	d.diags("DC")
	w.Flush()
	count = 0
	for _, f := range files {
		d.walk(f.AsNode(), func(n *ast.Node) {
			if !ast.IsIdentifier(n) || ast.IsDeclarationName(n) || n.Text() == "" || ast.IsQualifiedName(n.Parent) && n.Parent.AsQualifiedName().Right == n || count >= 400 {
				return
			}
			count++
			r := c.resolveName(n, n.Text(), ast.SymbolFlagsValue|ast.SymbolFlagsExportValue, c.getCannotFindNameDiagnosticForName(n), true, false)
			fmt.Fprintf(w, "N %s %s v=%s", d.name(n.Text()), d.at(n), d.sym(r))
			r = c.resolveName(n, n.Text(), ast.SymbolFlagsType, diagnostics.Cannot_find_name_0, true, false)
			fmt.Fprintf(w, " t=%s", d.sym(r))
			r = c.resolveName(n, n.Text(), ast.SymbolFlagsNamespace, diagnostics.Cannot_find_namespace_0, true, false)
			fmt.Fprintf(w, " n=%s\n", d.sym(r))
		})
	}
	d.diags("DN")
	w.Flush()
	count = 0
	clear(done)
	for _, n := range nodes {
		s := c.getSymbolOfDeclaration(n)
		if done[s] || count >= 60 || ast.IsSourceFile(n) {
			continue
		}
		done[s] = true
		count++
		at := nodes[(count*7)%len(nodes)]
		for _, m := range []ast.SymbolFlags{ast.SymbolFlagsValue, ast.SymbolFlagsType, ast.SymbolFlagsNamespace} {
			if s.Flags()&(m|ast.SymbolFlagsAlias) == 0 {
				continue
			}
			for _, compute := range []bool{false, true} {
				r := c.IsSymbolAccessible(s, at, m, compute)
				al := []string{}
				for _, a := range r.AliasesToMakeVisible {
					al = append(al, d.at(a))
				}
				sort.Strings(al)
				fmt.Fprintf(w, "V %s @%s m=%x %v = %d [%s] [%s] [%s] %s\n", d.sym(s), d.at(at), uint32(m), compute, r.Accessibility, d.name(r.ErrorSymbolName), d.name(r.ErrorModuleName), d.at(r.ErrorNode), strings.Join(al, ","))
			}
		}
	}
	d.diags("DV")
	w.Flush()
}

func (d *symDump) chains(s *ast.Symbol, at *ast.Node) {
	for _, m := range []ast.SymbolFlags{ast.SymbolFlagsValue, ast.SymbolFlagsType, ast.SymbolFlagsNamespace} {
		if s.Flags()&(m|ast.SymbolFlagsAlias) == 0 {
			continue
		}
		fmt.Fprintf(d.w, "C %s @%s m=%x n=%v", d.sym(s), d.at(at), uint32(m), d.c.needsQualification(s, at, m))
		fmt.Fprintf(d.w, " %s", d.list(d.c.getAccessibleSymbolChain(s, at, m, false)))
		fmt.Fprintf(d.w, " x%s", d.list(d.c.getAccessibleSymbolChain(s, at, m, true)))
		fmt.Fprintf(d.w, " c%s\n", d.list(d.c.getContainersOfSymbol(s, at, m)))
	}
}
