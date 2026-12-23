// go2blood: a one-time porting aid. Reads type-checked Go packages of the reference and writes Blood drafts.
// usage: go2blood -dir REF/tsc -out DIR pkgpath[:file.go,file2.go]...
package main

import (
	"flag"
	"fmt"
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"unicode"

	"golang.org/x/tools/go/packages"
)

const modPath = "github.com/microsoft/TypeScript/tsc/internal/"

var (
	info *types.Info
	fset *token.FileSet
	src  map[string][]byte
)

// ---------- names ----------

var acronyms = []string{"JSDoc", "JSX", "Jsx", "CommonJS", "NodeJS", "ESNext", "TSX", "JSON", "UTF16", "UTF8", "URI", "API", "ECMA", "AMD", "UMD", "CJS", "ESM", "ID", "JS", "TS", "ES", "IO", "OK"}
var re1 = regexp.MustCompile(`([A-Z]+)([A-Z][a-z])`)
var re2 = regexp.MustCompile(`([a-z0-9])([A-Z])`)

func rawSnake(s string) string {
	for _, a := range acronyms {
		var b strings.Builder
		for i := 0; i < len(s); {
			if strings.HasPrefix(s[i:], a) && !(i+len(a) < len(s) && s[i+len(a)] >= 'a' && s[i+len(a)] <= 'z') {
				b.WriteString(a[:1] + strings.ToLower(a[1:]))
				i += len(a)
				continue
			}
			b.WriteByte(s[i])
			i++
		}
		s = b.String()
	}
	s = re1.ReplaceAllString(s, "${1}_${2}")
	s = re2.ReplaceAllString(s, "${1}_${2}")
	return strings.ToLower(s)
}

func snake(s string) string {
	r := rawSnake(s)
	if r == "c" && !emitMode {
		return r
	}
	if v, ok := specialNames[r]; ok {
		return v
	}
	if keywords[r] {
		return r + "_"
	}
	return r
}

func upperSnake(s string) string { return strings.ToUpper(strings.TrimSuffix(snake(s), "_")) }

var keywords = map[string]bool{"region": true, "recur": true, "self": true, "type": true, "match": true, "is": true, "move": true, "mut": true, "view": true, "fn": true, "in": true, "fail": true, "fails": true, "needs": true, "provide": true, "service": true, "layer": true, "linear": true, "loop": true, "test": true, "trait": true, "impl": true, "where": true, "enum": true, "pub": true, "priv": true, "use": true, "let": true, "try": true, "catch": true, "bundle": true, "extern": true, "scope": true, "fork": true, "race": true, "all": true, "defer": true, "from": true, "requires": true, "ensures": true, "dyn": true, "as": true, "namespace": true, "assert": true, "const": true, "true": true, "false": true, "return": true, "break": true, "continue": true, "while": true, "for": true, "if": true, "else": true, "struct": true, "with": true, "default": true, "errdefer": true, "simd": true}

// emitMode is on for the printer and the transforms, where `c` is the emit context.
var emitMode bool

// handles are the pointer types that tsb stores as `u32` handles with a nil of their own.
var handles = map[string]string{"Type": "NIL_TYPE", "Signature": "NIL_SIGNATURE", "TypeMapper": "NIL_MAPPER", "FlowNode": "NIL_FLOW", "FlowList": "FlowList { i: 0 }", "IndexInfo": "NIL_INDEX_INFO", "TypePredicate": "NIL_PREDICATE", "TypeAlias": "NIL_ALIAS", "InferenceContext": "NIL_INFERENCE"}

var specialNames = map[string]string{"type": "ty", "namespace": "ns", "c": "c_", "type_node": "ty"}

// ---------- type classes ----------

type class int

const (
	cOther class = iota
	cNode
	cList
	cStr
	cInt
	cUint
	cBool
	cSlice
	cRange
	cKind
	cMap
	cFunc
	cStruct
	cPtr
	cSym
	cHandle
	cLinks
	cOut
)

func pkgOf(t types.Type) (string, string) {
	switch t := t.(type) {
	case *types.Named:
		if t.Obj().Pkg() == nil {
			return "", t.Obj().Name()
		}
		return strings.TrimPrefix(t.Obj().Pkg().Path(), modPath), t.Obj().Name()
	case *types.Alias:
		return pkgOf(types.Unalias(t))
	}
	return "", ""
}

func isNodeStruct(t types.Type) bool {
	p, n := pkgOf(t)
	if p != "ast" {
		return false
	}
	if n == "Node" || n == "SourceFile" || strings.HasSuffix(n, "Base") {
		return true
	}
	st, ok := t.Underlying().(*types.Struct)
	if !ok {
		return false
	}
	return hasBase(st, 0)
}

func hasBase(st *types.Struct, d int) bool {
	if d > 20 {
		return false
	}
	for i := 0; i < st.NumFields(); i++ {
		f := st.Field(i)
		if !f.Embedded() {
			continue
		}
		p, n := pkgOf(f.Type())
		if p == "ast" && n == "NodeBase" || n == "NodeDefault" {
			return true
		}
		if s2, ok := f.Type().Underlying().(*types.Struct); ok && hasBase(s2, d+1) {
			return true
		}
	}
	return false
}

func cls(t types.Type) class {
	if t == nil {
		return cOther
	}
	t = types.Unalias(t)
	switch u := t.(type) {
	case *types.Pointer:
		e := types.Unalias(u.Elem())
		if checkMode {
			if isDiagOut(t) {
				return cOut
			}
			if linkOf(t) != "" {
				return cLinks
			}
			if isRelation(t) {
				return cOther
			}
		}
		if isNodeStruct(e) {
			return cNode
		}
		p, n := pkgOf(e)
		if p == "ast" && (n == "NodeList" || n == "ModifierList") {
			return cList
		}
		if p == "ast" && n == "Symbol" {
			return cSym
		}
		if (p == "checker" || p == "ast") && handles[n] != "" {
			return cHandle
		}
		return cPtr
	case *types.Named:
		p, n := pkgOf(u)
		if p == "core" && n == "TextRange" {
			return cRange
		}
		if p == "ast" && n == "Kind" {
			return cKind
		}
	}
	switch u := t.Underlying().(type) {
	case *types.Basic:
		switch {
		case u.Info()&types.IsString != 0:
			return cStr
		case u.Info()&types.IsBoolean != 0:
			return cBool
		case u.Info()&types.IsUnsigned != 0:
			return cUint
		case u.Info()&types.IsInteger != 0:
			return cInt
		}
	case *types.Slice:
		return cSlice
	case *types.Map:
		return cMap
	case *types.Signature:
		return cFunc
	case *types.Struct:
		return cStruct
	}
	return cOther
}

func tyName(t types.Type, param bool) string {
	t = types.Unalias(t)
	if s := checkTyName(t, param); s != "" {
		return s
	}
	if tp, ok := t.(*types.Tuple); ok {
		var xs []string
		for i := 0; i < tp.Len(); i++ {
			xs = append(xs, tyName(tp.At(i).Type(), false))
		}
		return "(" + strings.Join(xs, ", ") + ")"
	}
	switch cls(t) {
	case cNode:
		return "Node"
	case cList:
		return "NodeList"
	case cSym:
		return "Symbol"
	case cRange:
		return "TextRange"
	case cKind:
		return "Kind"
	}
	if n, ok := t.(*types.Named); ok {
		pkg, name := pkgOf(n)
		if r, ok := typeNames[name]; ok {
			return r
		}
		if n.TypeArgs() != nil && n.TypeArgs().Len() > 0 {
			var xs []string
			for i := 0; i < n.TypeArgs().Len(); i++ {
				xs = append(xs, tyName(n.TypeArgs().At(i), false))
			}
			return typeIdent(name) + "<" + strings.Join(xs, ", ") + ">"
		}
		if b, ok := n.Underlying().(*types.Basic); ok && enumTypes[name] == "" && b.Info()&types.IsInteger != 0 {
			if b.Info()&types.IsUnsigned == 0 && (isFlagType(name) || pkg == "checker" && name != "InferencePriority" && name != "Ternary") {
				return "u32"
			}
			return tyName(b, param)
		}
		return typeIdent(name)
	}
	switch u := t.(type) {
	case *types.Basic:
		switch u.Kind() {
		case types.String, types.UntypedString:
			if param {
				return "view str"
			}
			return "str"
		case types.Bool, types.UntypedBool:
			return "bool"
		case types.Int, types.Int32, types.UntypedInt, types.UntypedRune:
			return "i32"
		case types.Int8:
			return "i8"
		case types.Int16:
			return "i16"
		case types.Int64:
			return "i64"
		case types.Uint, types.Uint32:
			return "u32"
		case types.Uint8:
			return "u8"
		case types.Uint16:
			return "u16"
		case types.Uint64:
			return "u64"
		case types.Float64:
			return "f64"
		}
		return u.Name()
	case *types.Slice:
		if param {
			return "[" + tyName(u.Elem(), false) + "]"
		}
		return "Vec<" + tyName(u.Elem(), false) + ">"
	case *types.Array:
		return fmt.Sprintf("[%s; %d]", tyName(u.Elem(), false), u.Len())
	case *types.Map:
		if s, ok := u.Elem().Underlying().(*types.Struct); ok && s.NumFields() == 0 {
			return "Set<" + tyName(u.Key(), false) + ">"
		}
		return "Map<" + tyName(u.Key(), false) + ", " + tyName(u.Elem(), false) + ">"
	case *types.Pointer:
		return tyName(u.Elem(), param)
	case *types.Signature:
		var xs []string
		for i := 0; i < u.Params().Len(); i++ {
			xs = append(xs, tyName(u.Params().At(i).Type(), true))
		}
		r := "()"
		if u.Results().Len() == 1 {
			r = tyName(u.Results().At(0).Type(), false)
		} else if u.Results().Len() > 1 {
			r = tyName(u.Results(), false)
		}
		return "(" + strings.Join(xs, ", ") + ") -> " + r
	case *types.TypeParam:
		return u.Obj().Name()
	case *types.Struct:
		return "()"
	case *types.Interface:
		return "Any"
	}
	return "TODO_" + t.String()
}

var typeNames = map[string]string{"Ternary": "i32", "NodeFactory": "EmitContext", "Tristate": "Tristate", "Builder": "std.bytes.Bytes"}
var enumTypes = map[string]string{"Tristate": "TS", "ModuleKind": "ModuleKind", "ScriptTarget": "ScriptTarget", "JsxEmit": "JsxEmit", "NewLineKind": "NewLineKind", "ModuleResolutionKind": "ModuleResolutionKind", "ModuleDetectionKind": "ModuleDetectionKind"}

func isFlagType(name string) bool {
	return strings.HasSuffix(name, "Flags") || flagTypes[name] || unsignedConstants[name]
}

// Enumerations whose constants tools/gen/flags.py writes as `u32`.
var flagTypes = map[string]bool{
	"ListFormat": true, "OuterExpressionKinds": true,
	"WideningKind": true, "CachedTypeKind": true, "DeclarationSpaces": true, "IntrinsicTypeKind": true,
	"MappedTypeNameTypeKind": true, "ReferenceHint": true, "IterationTypeKind": true, "UnusedKind": true,
	"UnionReduction": true, "JsxReferenceKind": true, "SignatureKind": true, "IndexKind": true,
	"MemberOverrideStatus": true, "MembersOrExportsResolutionKind": true, "TypePredicateKind": true, "AssignmentKind": true,
	"AccessKind": true, "JSDeclarationKind": true, "SemanticMeaning": true, "ModuleInstanceState": true,
	"TypeSystemPropertyName": true, "TypePrecedence": true,
}

func typeIdent(s string) string {
	r := []rune(s)
	r[0] = unicode.ToUpper(r[0])
	return string(r)
}

func copyType(t types.Type) bool {
	switch cls(t) {
	case cStr, cSlice, cMap, cPtr, cFunc, cOther, cStruct:
		return false
	}
	return true
}

func zero(t types.Type) string {
	if pooled(t) {
		return "List { i: 0 }"
	}
	if s := checkTyName(t, false); s == "Msg" {
		return ".None"
	} else if s == "Value" {
		return ".None"
	}
	switch cls(t) {
	case cLinks:
		return "0"
	case cOut:
		return "NO_OUT"
	case cNode:
		return "NIL"
	case cList:
		return "NIL_LIST"
	case cSym:
		return "NIL_SYMBOL"
	case cHandle:
		_, n := pkgOf(types.Unalias(types.Unalias(t).(*types.Pointer).Elem()))
		return handles[n]
	case cStr:
		return "\"\""
	case cInt, cUint:
		return "0"
	case cBool:
		return "false"
	case cSlice, cMap:
		return "[]"
	case cRange:
		return "TextRange.NONE"
	case cKind:
		return ".Unknown"
	case cPtr:
		return ".None"
	}
	if tp, ok := t.(*types.TypeParam); ok {
		return tp.Obj().Name() + ".zero()"
	}
	return tyName(t, false) + " {}"
}

// ---------- call graph for `mut c` ----------

type fnInfo struct {
	decl  *ast.FuncDecl
	calls map[types.Object]bool
	mutC  bool
	useC  bool
	mutR  bool
}

var fns = map[types.Object]*fnInfo{}

func recvName(o types.Object) string {
	f, ok := o.(*types.Func)
	if !ok {
		return ""
	}
	sig := f.Type().(*types.Signature)
	if sig.Recv() == nil {
		return ""
	}
	t := sig.Recv().Type()
	if p, ok := types.Unalias(t).(*types.Pointer); ok {
		t = p.Elem()
	}
	_, n := pkgOf(t)
	return n
}

func pkgShort(o types.Object) string {
	if o == nil || o.Pkg() == nil {
		return ""
	}
	return strings.TrimPrefix(o.Pkg().Path(), modPath)
}

// isHoverOnly: every caller in the compiler passes nil for a `*VerbosityContext`, so the parameter is dropped.
func isHoverOnly(t types.Type) bool {
	p, ok := types.Unalias(t).(*types.Pointer)
	if t == nil || !ok {
		return false
	}
	_, n := pkgOf(p.Elem())
	return n == "VerbosityContext"
}

func isCtxType(t types.Type) bool {
	if t == nil {
		return false
	}
	if p, ok := types.Unalias(t).(*types.Pointer); ok {
		t = p.Elem()
	}
	p, n := pkgOf(t)
	return p == "printer" && (n == "EmitContext" || n == "NodeFactory") || p == "ast" && n == "NodeFactory"
}

func isVisitorType(t types.Type) bool {
	if t == nil {
		return false
	}
	if p, ok := types.Unalias(t).(*types.Pointer); ok {
		t = p.Elem()
	}
	p, n := pkgOf(t)
	return p == "ast" && n == "NodeVisitor"
}

var ctxReadOnly = regexp.MustCompile(`^(EmitFlags|Original|MostOriginal|ParseNode|CommentRange|SourceMapRange|TokenSourceMapRange|HasAutoGenerateInfo|GetAutoGenerateInfo|GetNodeForGeneratedName|getNodeForGeneratedNameWorker|IsCallToHelper|HasExternalHelpers|isCustomPrologue|isHoistedFunction|isHoistedVariableStatement|AssignedName|ClassThis|TextSource|GetTypeNode|GetSynthetic.*|Get.*Helpers|isIgnorableParen|AsNodeFactory|SnippetElement|DisplayTypeArguments|IsFileLevelUniqueName|Split.*)$`)

func calleeObj(e ast.Expr) types.Object {
	switch f := ast.Unparen(e).(type) {
	case *ast.Ident:
		return info.Uses[f]
	case *ast.SelectorExpr:
		return info.Uses[f.Sel]
	case *ast.IndexExpr:
		return calleeObj(f.X)
	}
	return nil
}

func analyze(pkgs []*packages.Package) {
	for _, p := range pkgs {
		for _, f := range p.Syntax {
			for _, d := range f.Decls {
				fd, ok := d.(*ast.FuncDecl)
				if !ok || fd.Body == nil {
					continue
				}
				o := p.TypesInfo.Defs[fd.Name]
				fi := &fnInfo{decl: fd, calls: map[types.Object]bool{}}
				fns[o] = fi
				info = p.TypesInfo
				ast.Inspect(fd.Body, func(n ast.Node) bool {
					switch n := n.(type) {
					case *ast.CallExpr:
						co := calleeObj(n.Fun)
						if co == nil {
							return true
						}
						fi.calls[co] = true
						r := recvName(co)
						if r == "NodeFactory" || r == "EmitContext" {
							fi.useC = true
							if !ctxReadOnly.MatchString(co.Name()) {
								fi.mutC = true
							}
						}
						if r == "NodeVisitor" {
							fi.mutC = true
						}
						if (pkgShort(co) == "ast" || pkgShort(co) == "scanner") && co.Name() != "" {
							fi.useC = true
						}
					case *ast.SelectorExpr:
						if cls(info.TypeOf(n.X)) == cNode || cls(info.TypeOf(n.X)) == cList {
							fi.useC = true
						}
					case *ast.AssignStmt:
						for _, l := range n.Lhs {
							if s, ok := l.(*ast.SelectorExpr); ok {
								k := cls(info.TypeOf(s.X))
								if k == cNode || k == cList {
									fi.mutC = true
								}
							}
						}
					}
					return true
				})
			}
		}
	}
	for changed := true; changed; {
		changed = false
		for _, fi := range fns {
			for o := range fi.calls {
				if g := fns[o]; g != nil {
					if g.mutC && !fi.mutC {
						fi.mutC, fi.useC = true, true
						changed = true
					}
					if g.useC && !fi.useC {
						fi.useC = true
						changed = true
					}
				}
			}
		}
	}
	for o, fi := range fns {
		if pkgShort(o) == "printer" && recvName(o) != "NodeFactory" && recvName(o) != "EmitContext" {
			fi.useC = fi.useC || fi.mutC
			fi.mutC = false
		}
		if fi.mutC {
			fi.useC = true
		}
	}
}

func main() {
	root := flag.String("root", "", "tsb checkout, for the checker's model")
	stubsOnly := flag.Bool("stubs", false, "write src/check/stubs_gen.blood and no drafts")
	dir := flag.String("dir", "", "reference module dir")
	out := flag.String("out", "", "output dir")
	flag.Parse()
	var pats []string
	want := map[string]map[string]bool{}
	for _, a := range flag.Args() {
		p, files, _ := strings.Cut(a, ":")
		pats = append(pats, "./internal/"+p)
		m := map[string]bool{}
		for _, f := range strings.Split(files, ",") {
			if f != "" {
				m[f] = true
			}
		}
		want[p] = m
	}
	cfg := &packages.Config{Dir: *dir, Mode: packages.NeedName | packages.NeedFiles | packages.NeedSyntax | packages.NeedTypes | packages.NeedTypesInfo | packages.NeedImports | packages.NeedDeps}
	pkgs, err := packages.Load(cfg, pats...)
	if err != nil {
		panic(err)
	}
	for _, p := range pkgs {
		for _, e := range p.Errors {
			fmt.Fprintln(os.Stderr, e)
		}
	}
	analyze(pkgs)
	setupCheck(*root)
	var stubs []stub
	os.MkdirAll(*out, 0o755)
	for _, p := range pkgs {
		info = p.TypesInfo
		fset = p.Fset
		short := strings.TrimPrefix(p.PkgPath, modPath)
		for _, f := range p.Syntax {
			base := filepath.Base(fset.Position(f.Package).Filename)
			if len(want[short]) > 0 && !want[short][base] {
				continue
			}
			g := &gen{file: f, pkg: short, emit: short == "printer" || strings.HasPrefix(short, "transformers")}
			emitMode = g.emit
			checkMode = short == "checker"
			if *stubsOnly {
				for _, d := range f.Decls {
					if fd, ok := d.(*ast.FuncDecl); ok && !strings.HasSuffix(base, "_test.go") {
						if s := g.stubOf(fd, base); s.name != "" {
							stubs = append(stubs, s)
						}
					}
				}
				continue
			}
			g.comments = ast.NewCommentMap(fset, f, f.Comments)
			text := g.genFile()
			name := strings.ReplaceAll(short, "/", "_") + "_" + strings.TrimSuffix(base, ".go") + ".blood"
			if err := os.WriteFile(filepath.Join(*out, name), []byte(text), 0o644); err != nil {
				panic(err)
			}
		}
	}
	if *stubsOnly {
		writeStubs(*root, stubs)
	}
	_ = strconv.Itoa
	_ = constant.MakeBool
}
