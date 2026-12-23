// Development-time oracle for the binder. It links the reference compiler (Go) and never ships with tsb.
// tests/bind/run.sh copies this file into the reference checkout, because Go only lets code inside that module
// import its internal packages.
//
//	bindoracle split <reference tsc dir> <corpus dir>   splits every test case into its files and writes list.txt
//	bindoracle dump <corpus dir> <list> <out>           binds each listed file and writes the canonical dump
//	bindoracle bench <file> <iterations>                times parse and bind of one file
package main

import (
	"bufio"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/binder"
	"github.com/microsoft/TypeScript/tsc/internal/core"
	"github.com/microsoft/TypeScript/tsc/internal/diagnostics"
	"github.com/microsoft/TypeScript/tsc/internal/parser"
	"github.com/microsoft/TypeScript/tsc/internal/testrunner"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
)

func check(err error) {
	if err != nil {
		panic(err)
	}
}

func main() {
	switch os.Args[1] {
	case "split":
		split(os.Args[2], os.Args[3])
	case "dump":
		dumpAll(os.Args[2], os.Args[3], os.Args[4])
	case "bench":
		n, err := strconv.Atoi(os.Args[3])
		check(err)
		bench(os.Args[2], n)
	default:
		panic("unknown command " + os.Args[1])
	}
}

var extensions = []string{".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs", ".json"}

type unit struct{ name, content string }

func split(ref string, out string) {
	var list []string
	add := func(path string, content string) {
		full := filepath.Join(out, path)
		check(os.MkdirAll(filepath.Dir(full), 0o755))
		// The reference's file system drops a byte order mark before the parser sees the text.
		check(os.WriteFile(full, []byte(strings.TrimPrefix(content, "\ufeff")), 0o644))
		list = append(list, path)
	}
	for _, suite := range []string{"compiler", "conformance", "transpile"} {
		root := filepath.Join(ref, "testdata/tests/cases", suite)
		check(filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
			check(err)
			if d.IsDir() || !slices.Contains(extensions, filepath.Ext(path)) {
				return nil
			}
			data, err := os.ReadFile(path)
			check(err)
			rel, err := filepath.Rel(root, path)
			check(err)
			units, err := splitUnits(string(data), rel)
			if err != nil {
				fmt.Fprintln(os.Stderr, "skipped", rel, err)
				return nil
			}
			for i, u := range units {
				base := filepath.Base(strings.ReplaceAll(u.name, "\\", "/"))
				if !slices.Contains(extensions, filepath.Ext(base)) {
					continue
				}
				add(filepath.Join(suite, rel+".d", strconv.Itoa(i), base), u.content)
			}
			return nil
		}))
	}
	for _, dir := range []string{"internal/bundled/libs", "testdata/tests/lib", "testdata/fixtures"} {
		root := filepath.Join(ref, dir)
		check(filepath.WalkDir(root, func(path string, d os.DirEntry, err error) error {
			check(err)
			if d.IsDir() || !slices.Contains(extensions, filepath.Ext(path)) {
				return nil
			}
			data, err := os.ReadFile(path)
			check(err)
			rel, err := filepath.Rel(root, path)
			check(err)
			add(filepath.Join(filepath.Base(dir), rel), string(data))
			return nil
		}))
	}
	check(os.WriteFile(filepath.Join(out, "list.txt"), []byte(strings.Join(list, "\n")+"\n"), 0o644))
	fmt.Println(len(list), "files")
}

func splitUnits(code string, name string) (units []unit, err error) {
	defer func() {
		if r := recover(); r != nil {
			err = fmt.Errorf("%v", r)
		}
	}()
	units, _, _, _, err = testrunner.ParseTestFilesAndSymlinks(code, name, func(filename string, content string, _ map[string]string) (unit, error) {
		return unit{filename, content}, nil
	})
	return units, err
}

func parse(fileName string, text string) *ast.SourceFile {
	rooted := tspath.ToRootedFilePath(fileName, "/")
	return parser.ParseSourceFile(ast.SourceFileParseOptions{FileName: rooted, PathKey: tspath.PathKey(fileName)}, text, core.GetScriptKindFromFileName(rooted))
}

func dumpAll(corpus string, listFile string, out string) {
	data, err := os.ReadFile(listFile)
	check(err)
	list := strings.Fields(strings.ReplaceAll(string(data), " ", "\x00"))
	for i := range list {
		list[i] = strings.ReplaceAll(list[i], "\x00", " ")
	}
	results := make([]string, len(list))
	var wg sync.WaitGroup
	sem := make(chan struct{}, runtime.NumCPU())
	f, err := os.Create(out)
	check(err)
	w := bufio.NewWriterSize(f, 1<<20)
	const chunk = 256
	for start := 0; start < len(list); start += chunk {
		end := min(start+chunk, len(list))
		for i := start; i < end; i++ {
			wg.Add(1)
			sem <- struct{}{}
			go func() {
				defer func() { <-sem; wg.Done() }()
				text, err := os.ReadFile(filepath.Join(corpus, list[i]))
				check(err)
				results[i] = dumpFile(list[i], string(text))
			}()
		}
		wg.Wait()
		for i := start; i < end; i++ {
			_, err := w.WriteString(results[i])
			check(err)
			results[i] = ""
		}
	}
	check(w.Flush())
	check(f.Close())
}

// Flags the binder writes. The rest come from the parser.
const bindFlags = ast.NodeFlagsExportContext | ast.NodeFlagsContainsThis | ast.NodeFlagsHasImplicitReturn | ast.NodeFlagsHasExplicitReturn |
	ast.NodeFlagsHasAsyncFunctions | ast.NodeFlagsThisNodeOrAnySubNodesHasError | ast.NodeFlagsUnreachable

type dumper struct {
	sb      strings.Builder
	nodes   map[*ast.Node]int
	list    []*ast.Node
	symbols map[*ast.Symbol]int
	symList []*ast.Symbol
	flows   map[*ast.FlowNode]int
	flowLst []*ast.FlowNode
}

func (d *dumper) node(n *ast.Node) string {
	if n == nil {
		return "-"
	}
	if i, ok := d.nodes[n]; ok {
		return strconv.Itoa(i)
	}
	return fmt.Sprintf("?%d@%d-%d", n.Kind, n.Pos(), n.End())
}

func (d *dumper) sym(s *ast.Symbol) string {
	if s == nil {
		return "-"
	}
	i, ok := d.symbols[s]
	if !ok {
		i = len(d.symList)
		d.symbols[s] = i
		d.symList = append(d.symList, s)
	}
	return strconv.Itoa(i)
}

func (d *dumper) flow(f *ast.FlowNode) string {
	if f == nil {
		return "-"
	}
	i, ok := d.flows[f]
	if !ok {
		i = len(d.flowLst)
		d.flows[f] = i
		d.flowLst = append(d.flowLst, f)
	}
	return strconv.Itoa(i)
}

func (d *dumper) table(t ast.SymbolTable) string {
	if t == nil {
		return "-"
	}
	var parts []string
	for key, s := range t.All() {
		id := d.sym(s)
		if key != s.Name() {
			id += "=" + d.name(key)
		}
		parts = append(parts, id)
	}
	return "[" + strings.Join(parts, ",") + "]"
}

func (d *dumper) flowList(l *ast.FlowList) string {
	if l == nil {
		return "-"
	}
	var parts []string
	for ; l != nil; l = l.Next {
		parts = append(parts, d.flow(l.Flow))
	}
	return "[" + strings.Join(parts, ",") + "]"
}

// quote escapes every byte that isn't printable ASCII, which is easier to reproduce than Go's idea of printable.
func quote(s string) string {
	var sb strings.Builder
	sb.WriteByte('"')
	for i := range len(s) {
		if c := s[i]; c < 0x20 || c > 0x7e || c == '"' || c == '\\' {
			fmt.Fprintf(&sb, "\\x%02x", c)
		} else {
			sb.WriteByte(c)
		}
	}
	sb.WriteByte('"')
	return sb.String()
}

// Private names embed a symbol id and ambient module patterns a node id; print the canonical number instead.
func (d *dumper) name(name string) string {
	rest, ok := strings.CutPrefix(name, ast.InternalSymbolNamePrefix)
	if !ok {
		return quote(name)
	}
	if priv, ok := strings.CutPrefix(rest, "#"); ok {
		id, desc, _ := strings.Cut(priv, "@")
		for i := 0; i < len(d.symList); i++ {
			if strconv.FormatUint(uint64(ast.GetSymbolId(d.symList[i])), 10) == id {
				return "^" + quote("#"+desc) + "@" + strconv.Itoa(i)
			}
		}
		return "^" + quote("#"+desc) + "@?"
	}
	if at := strings.LastIndex(rest, "\"pattern@"); at >= 0 {
		id := rest[at+len("\"pattern@"):]
		for i, n := range d.list {
			if strconv.FormatUint(uint64(ast.GetNodeId(n)), 10) == id {
				return "^" + quote(rest[:at+1]) + "@" + strconv.Itoa(i)
			}
		}
	}
	return "^" + quote(rest)
}

func (d *dumper) diagnostic(prefix string, diag *ast.Diagnostic) {
	fmt.Fprintf(&d.sb, "%s %d %d %d", prefix, diag.Pos(), diag.End(), diag.Code())
	for _, a := range diag.MessageArgs() {
		d.sb.WriteByte(' ')
		// getDisplayName can return an internal name, such as "\xFEcall".
		d.sb.WriteString(d.name(a))
	}
	d.sb.WriteByte('\n')
	for _, r := range diag.RelatedInformation() {
		d.diagnostic(prefix+"R", r)
	}
}

// bound lists everything the binder stored on n.
func (d *dumper) bound(n *ast.Node) string {
	var sb strings.Builder
	if f := n.Flags & bindFlags; f != 0 {
		fmt.Fprintf(&sb, " b=%x", uint32(f))
	}
	if s := n.Symbol(); s != nil {
		sb.WriteString(" s=" + d.sym(s))
	}
	if s := n.LocalSymbol(); s != nil {
		sb.WriteString(" l=" + d.sym(s))
	}
	if data := n.LocalsContainerData(); data != nil {
		if data.Locals != nil {
			sb.WriteString(" t=" + d.table(data.Locals))
		}
		if data.NextContainer != nil {
			sb.WriteString(" n=" + d.node(data.NextContainer))
		}
	}
	if data := n.FlowNodeData(); data != nil && data.FlowNode != nil {
		sb.WriteString(" f=" + d.flow(data.FlowNode))
	}
	if data := n.BodyData(); data != nil && data.EndFlowNode != nil {
		sb.WriteString(" e=" + d.flow(data.EndFlowNode))
	}
	if f := returnFlow(n); f != nil {
		sb.WriteString(" r=" + d.flow(f))
	}
	if data := n.CaseOrDefaultClauseData(); data != nil && data.FallthroughFlowNode != nil {
		sb.WriteString(" h=" + d.flow(data.FallthroughFlowNode))
	}
	return sb.String()
}

func dumpFile(path string, text string) (result string) {
	defer func() {
		if r := recover(); r != nil {
			result = fmt.Sprintf("F %s\nPANIC %q\n", path, fmt.Sprint(r))
		}
	}()
	file := parse(path, text)
	binder.BindSourceFile(file)
	d := &dumper{nodes: map[*ast.Node]int{}, symbols: map[*ast.Symbol]int{}, flows: map[*ast.FlowNode]int{}}
	var visit func(n *ast.Node) bool
	visit = func(n *ast.Node) bool {
		d.nodes[n] = len(d.list)
		d.list = append(d.list, n)
		n.ForEachChild(visit)
		return false
	}
	visit(file.AsNode())
	fmt.Fprintf(&d.sb, "F %s\n", path)
	fmt.Fprintf(&d.sb, "H %d %s %s %d\n", len(d.list), d.node(file.ExternalModuleIndicator), d.node(file.CommonJSModuleIndicator), len(file.Diagnostics()))
	for i, n := range d.list {
		fmt.Fprintf(&d.sb, "N %d %d %d %d %x\n", i, n.Kind, n.Pos(), n.End(), uint32(n.Flags&^bindFlags))
	}
	fmt.Fprintf(&d.sb, "C %d\n", file.SymbolCount)
	for i, n := range d.list {
		if line := d.bound(n); line != "" {
			fmt.Fprintf(&d.sb, "B %d%s\n", i, line)
		}
	}
	if file.GlobalExports != nil {
		fmt.Fprintf(&d.sb, "G %s\n", d.table(file.GlobalExports))
	}
	for _, p := range file.PatternAmbientModules {
		fmt.Fprintf(&d.sb, "P %s %d %s\n", quote(p.Pattern.Text), p.Pattern.StarIndex, d.sym(p.Symbol))
	}
	for i := 0; i < len(d.symList); i++ {
		s := d.symList[i]
		d.sym(s.Parent())
		d.sym(s.ExportSymbol())
		d.table(s.Members())
		d.table(s.Exports())
	}
	for i := 0; i < len(d.symList); i++ {
		s := d.symList[i]
		var decls []string
		for _, n := range s.Declarations() {
			decls = append(decls, d.node(n))
		}
		fmt.Fprintf(&d.sb, "S %d %s %x d=[%s] v=%s p=%s x=%s m=%s e=%s\n", i, d.name(s.Name()), uint32(s.Flags()), strings.Join(decls, ","),
			d.node(s.ValueDeclaration()), d.sym(s.Parent()), d.sym(s.ExportSymbol()), d.table(s.Members()), d.table(s.Exports()))
	}
	for i := 0; i < len(d.flowLst); i++ {
		f := d.flowLst[i]
		fmt.Fprintf(&d.sb, "L %d %x", i, uint32(f.Flags))
		switch {
		case f.Flags&ast.FlowFlagsSwitchClause != 0:
			data := f.Node.AsFlowSwitchClauseData()
			fmt.Fprintf(&d.sb, " w=%s,%d,%d", d.node(data.SwitchStatement), data.ClauseStart, data.ClauseEnd)
		case f.Flags&ast.FlowFlagsReduceLabel != 0:
			data := f.Node.AsFlowReduceLabelData()
			fmt.Fprintf(&d.sb, " r=%s,%s", d.flow(data.Target), d.flowList(data.Antecedents))
		case f.Node != nil:
			d.sb.WriteString(" n=" + d.node(f.Node))
		}
		if f.Antecedent != nil {
			d.sb.WriteString(" a=" + d.flow(f.Antecedent))
		}
		if f.Antecedents != nil {
			d.sb.WriteString(" as=" + d.flowList(f.Antecedents))
		}
		d.sb.WriteByte('\n')
	}
	for _, diag := range file.BindDiagnostics() {
		d.diagnostic("D", diag)
	}
	d.resolveNames()
	d.resolveReferences()
	return d.sb.String()
}

// Resolves every identifier as a value, a type and a namespace, without a checker, and lists what the resolver answers
// and what it tells its callbacks.
func (d *dumper) resolveNames() {
	var log strings.Builder
	r := &binder.NameResolver{
		CompilerOptions: &core.CompilerOptions{Target: core.ScriptTargetES2015, IsolatedModules: core.TSTrue},
		Error: func(location *ast.Node, message *diagnostics.Message, args ...any) *ast.Diagnostic {
			fmt.Fprintf(&log, " x=%s,%d", d.node(location), message.Code())
			for _, a := range args {
				log.WriteString("," + quote(a.(string)))
			}
			return nil
		},
		OnPropertyWithInvalidInitializer: func(_ *ast.Node, _ string, declaration *ast.Node, result *ast.Symbol) bool {
			log.WriteString(" i=" + d.node(declaration) + "," + d.sym(result))
			return result == nil
		},
		OnFailedToResolveSymbol: func(_ *ast.Node, _ string, _ ast.SymbolFlags, _ *diagnostics.Message) {
			log.WriteString(" f")
		},
		OnSuccessfullyResolvedSymbol: func(_ *ast.Node, _ *ast.Symbol, _ ast.SymbolFlags, last *ast.Node, associated *ast.Node, deferred bool) {
			fmt.Fprintf(&log, " l=%s,%s", d.node(last), d.node(associated))
			// The checker reads it only with an associated declaration, and tsb works it out only then.
			if associated != nil {
				fmt.Fprintf(&log, ",%t", deferred)
			}
		},
	}
	r.ArgumentsSymbol = ast.NewSymbol()
	r.RequireSymbol = ast.NewSymbol()
	name := func(s *ast.Symbol) string {
		switch s {
		case r.ArgumentsSymbol:
			return "arguments"
		case r.RequireSymbol:
			return "require"
		}
		return d.sym(s)
	}
	r.SymbolReferenced = func(s *ast.Symbol, _ ast.SymbolFlags) { log.WriteString(" u=" + name(s)) }
	for i, n := range d.list {
		if n.Kind != ast.KindIdentifier {
			continue
		}
		for m, meaning := range []ast.SymbolFlags{ast.SymbolFlagsValue | ast.SymbolFlagsExportValue | ast.SymbolFlagsAlias, ast.SymbolFlagsType, ast.SymbolFlagsNamespace} {
			log.Reset()
			s := r.Resolve(n, n.Text(), meaning, diagnostics.Cannot_find_name_0, true, false)
			shown := name(s)
			if shown != "-" || log.String() != " f" {
				fmt.Fprintf(&d.sb, "R %d %d %s%s\n", i, m, shown, log.String())
			}
		}
	}
}

// Asks the emitter's questions about every identifier, without a checker: the export container with and without locals, the
// import, the value's declarations, first the main one, and the member's.
func (d *dumper) resolveReferences() {
	r := binder.NewReferenceResolver(&core.CompilerOptions{Target: core.ScriptTargetES2015}, binder.ReferenceResolverHooks{})
	for i, n := range d.list {
		if n.Kind != ast.KindIdentifier {
			continue
		}
		answers := []*ast.Node{r.GetReferencedExportContainer(n, false), r.GetReferencedExportContainer(n, true),
			r.GetReferencedImportDeclaration(n), r.GetReferencedMemberValueDeclaration(n), r.GetReferencedValueDeclaration(n)}
		answers = append(answers, r.GetReferencedValueDeclarations(n)...)
		if !slices.ContainsFunc(answers, func(a *ast.Node) bool { return a != nil }) {
			continue
		}
		fmt.Fprintf(&d.sb, "Q %d", i)
		for _, a := range answers {
			d.sb.WriteString(" " + d.node(a))
		}
		d.sb.WriteString("\n")
	}
}

func returnFlow(n *ast.Node) *ast.FlowNode {
	switch n.Kind {
	case ast.KindConstructor:
		return n.AsConstructorDeclaration().ReturnFlowNode
	case ast.KindFunctionDeclaration:
		return n.AsFunctionDeclaration().ReturnFlowNode
	case ast.KindFunctionExpression:
		return n.AsFunctionExpression().ReturnFlowNode
	case ast.KindClassStaticBlockDeclaration:
		return n.AsClassStaticBlockDeclaration().ReturnFlowNode
	}
	return nil
}

func bench(path string, n int) {
	text, err := os.ReadFile(path)
	check(err)
	var parseTimes, bindTimes []time.Duration
	symbols, nodes := 0, 0
	for range n {
		runtime.GC()
		t0 := time.Now()
		file := parse(path, string(text))
		t1 := time.Now()
		binder.BindSourceFile(file)
		t2 := time.Now()
		parseTimes = append(parseTimes, t1.Sub(t0))
		bindTimes = append(bindTimes, t2.Sub(t1))
		symbols, nodes = file.SymbolCount, file.NodeCount
	}
	slices.Sort(parseTimes)
	slices.Sort(bindTimes)
	fmt.Printf("%s bytes=%d nodes=%d symbols=%d parse_min=%v parse_med=%v bind_min=%v bind_med=%v n=%d\n", filepath.Base(path), len(text), nodes, symbols,
		parseTimes[0], parseTimes[n/2], bindTimes[0], bindTimes[n/2], n)
}
