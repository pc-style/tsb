// parse_oracle prints the reference parser's trees, so tools/parse_oracle/compare.py can check tsb's parser against them.
// It is a development-time oracle: build.sh compiles it inside a private copy of the reference tree.
//
//	parse_oracle split OUT DIR...   write every unit of every test case (// @filename) to OUT/<case>/<unit>
//	parse_oracle hash LIST          one line per file named in LIST: path, then a hash per section, then the node count
//	parse_oracle dump FILE          the text those hashes are taken over
//	parse_oracle bench LIST N       parse every file N times on one thread and report the best round
//
// The dump has four sections. T is the tree in preorder: "depth kind pos end flags [extra]", with "depth [ pos end count"
// before the elements of each node list. D is the diagnostics, F the source file's own fields, J the eager JSDoc trees.
// tests/parse/dump.blood prints the same text for tsb: `blood build parse_dump.main -o OUT`.
package main

import (
	"bufio"
	"bytes"
	"encoding/binary"
	"fmt"
	"hash/fnv"
	"os"
	"path/filepath"
	"runtime/debug"
	"strings"
	"time"
	"unicode/utf16"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/core"
	"github.com/microsoft/TypeScript/tsc/internal/parser"
	"github.com/microsoft/TypeScript/tsc/internal/testrunner"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
)

func check(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func parse(path string, text string) *ast.SourceFile {
	name := tspath.ToRootedFilePath(path, "/")
	return parser.ParseSourceFile(ast.SourceFileParseOptions{FileName: name}, text, core.EnsureScriptKindFromFileName(name))
}

func read(path string) string {
	data, err := os.ReadFile(path)
	check(err)
	// The reference's file system does this before the parser sees the text (decodeBytes in internal/vfs/internal).
	// Its own functions can't read the corpus: they take the backslashes in some unit names for separators.
	var order binary.ByteOrder
	switch {
	case bytes.HasPrefix(data, []byte{0xFF, 0xFE}):
		order = binary.LittleEndian
	case bytes.HasPrefix(data, []byte{0xFE, 0xFF}):
		order = binary.BigEndian
	default:
		return strings.TrimPrefix(string(data), "\xef\xbb\xbf")
	}
	units := make([]uint16, len(data)/2-1)
	for i := range units {
		units[i] = order.Uint16(data[2+2*i:])
	}
	return string(utf16.Decode(units))
}

func quote(b *strings.Builder, s string) {
	b.WriteString(" \"")
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < 0x20 || c >= 0x7f || c == '"' || c == '\\' {
			fmt.Fprintf(b, "\\x%02x", c)
		} else {
			b.WriteByte(c)
		}
	}
	b.WriteByte('"')
}

func flag(b *strings.Builder, name string, on bool) {
	if on {
		b.WriteByte(' ')
		b.WriteString(name)
	}
}

func extras(b *strings.Builder, n *ast.Node) {
	switch n.Kind {
	case ast.KindIdentifier, ast.KindPrivateIdentifier:
		quote(b, n.Text())
	case ast.KindStringLiteral, ast.KindNumericLiteral, ast.KindBigIntLiteral, ast.KindRegularExpressionLiteral,
		ast.KindNoSubstitutionTemplateLiteral:
		quote(b, n.Text())
		fmt.Fprintf(b, " %d", n.LiteralLikeData().TokenFlags)
	case ast.KindTemplateHead, ast.KindTemplateMiddle, ast.KindTemplateTail:
		t := n.TemplateLiteralLikeData()
		quote(b, n.Text())
		quote(b, t.RawText)
		fmt.Fprintf(b, " %d", t.TemplateFlags)
	case ast.KindJsxText:
		quote(b, n.AsJsxText().Text)
		flag(b, "ws", n.AsJsxText().ContainsOnlyTriviaWhiteSpaces)
	case ast.KindPrefixUnaryExpression:
		fmt.Fprintf(b, " %d", n.AsPrefixUnaryExpression().Operator)
	case ast.KindPostfixUnaryExpression:
		fmt.Fprintf(b, " %d", n.AsPostfixUnaryExpression().Operator)
	case ast.KindTypeOperator:
		fmt.Fprintf(b, " %d", n.AsTypeOperatorNode().Operator)
	case ast.KindMetaProperty:
		fmt.Fprintf(b, " %d", n.AsMetaProperty().KeywordToken)
	case ast.KindHeritageClause:
		fmt.Fprintf(b, " %d", n.AsHeritageClause().Token)
	case ast.KindModuleDeclaration:
		fmt.Fprintf(b, " %d", n.AsModuleDeclaration().Keyword)
	case ast.KindImportClause:
		fmt.Fprintf(b, " %d", n.AsImportClause().PhaseModifier)
	case ast.KindImportAttributes:
		fmt.Fprintf(b, " %d", n.AsImportAttributes().Token)
		flag(b, "ml", n.AsImportAttributes().MultiLine)
	case ast.KindBlock:
		flag(b, "ml", n.AsBlock().MultiLine)
	case ast.KindArrayLiteralExpression:
		flag(b, "ml", n.AsArrayLiteralExpression().MultiLine)
	case ast.KindObjectLiteralExpression:
		flag(b, "ml", n.AsObjectLiteralExpression().MultiLine)
	case ast.KindImportSpecifier, ast.KindExportSpecifier, ast.KindExportDeclaration, ast.KindImportEqualsDeclaration:
		flag(b, "type", n.IsTypeOnly())
	case ast.KindExportAssignment:
		flag(b, "eq", n.AsExportAssignment().IsExportEquals)
	case ast.KindImportType:
		flag(b, "typeof", n.AsImportTypeNode().IsTypeOf)
	case ast.KindJSDocText, ast.KindJSDocLink, ast.KindJSDocLinkCode, ast.KindJSDocLinkPlain:
		quote(b, n.Text())
	case ast.KindJSDocTypeLiteral:
		flag(b, "array", n.AsJSDocTypeLiteral().IsArrayType)
	case ast.KindJSDocParameterTag, ast.KindJSDocPropertyTag:
		flag(b, "bracketed", n.AsJSDocParameterOrPropertyTag().IsBracketed)
		flag(b, "namefirst", n.AsJSDocParameterOrPropertyTag().IsNameFirst)
	}
}

// tree appends node's subtree. The patched ast.DumpList hook reports each node list ForEachChild enters.
func tree(b *strings.Builder, node *ast.Node, depth int, parent *ast.Node) {
	fmt.Fprintf(b, "%d %d %d %d %d", depth, node.Kind, node.Pos(), node.End(), node.Flags)
	extras(b, node)
	if node.Parent != parent {
		if node.Parent == nil {
			b.WriteString(" !nil")
		} else {
			fmt.Fprintf(b, " !%d:%d:%d", node.Parent.Kind, node.Parent.Pos(), node.Parent.End())
		}
	}
	b.WriteByte('\n')
	save := ast.DumpList
	ast.DumpList = func(list *ast.NodeList) {
		fmt.Fprintf(b, "%d [ %d %d %d\n", depth+1, list.Pos(), list.End(), len(list.Nodes))
	}
	node.ForEachChild(func(child *ast.Node) bool {
		tree(b, child, depth+1, node)
		return false
	})
	ast.DumpList = save
}

func diagnostics(b *strings.Builder, tag string, list []*ast.Diagnostic) {
	for _, d := range list {
		fmt.Fprintf(b, "%s %d %d %d", tag, d.Code(), d.Pos(), d.End())
		for _, a := range d.MessageArgs() {
			quote(b, a)
		}
		b.WriteByte('\n')
		diagnostics(b, tag+">", d.RelatedInformation())
	}
}

func ref(b *strings.Builder, tag string, n *ast.Node) {
	if n != nil {
		fmt.Fprintf(b, "%s %d %d %d\n", tag, n.Kind, n.Pos(), n.End())
	}
}

func files(b *strings.Builder, tag string, list []*ast.FileReference) {
	for _, r := range list {
		fmt.Fprintf(b, "%s %d %d %d", tag, r.Pos(), r.End(), r.ResolutionMode)
		quote(b, r.FileName)
		flag(b, "preserve", r.Preserve)
		b.WriteByte('\n')
	}
}

func fields(b *strings.Builder, f *ast.SourceFile) {
	fmt.Fprintf(b, "kind %d variant %d decl %t identifiers %d uri %d nodes %d\n", f.ScriptKind, f.LanguageVariant, f.IsDeclarationFile,
		f.IdentifierCount, f.UsesUriStyleNodeCoreModules, f.NodeCount)
	ref(b, "module", f.ExternalModuleIndicator)
	ref(b, "commonjs", f.CommonJSModuleIndicator)
	for _, n := range f.Imports() {
		ref(b, "import", n)
	}
	for _, n := range f.ModuleAugmentations {
		ref(b, "augmentation", n)
	}
	for _, s := range f.AmbientModuleNames {
		b.WriteString("ambient")
		quote(b, s)
		b.WriteByte('\n')
	}
	files(b, "path", f.ReferencedFiles)
	files(b, "types", f.TypeReferenceDirectives)
	files(b, "lib", f.LibReferenceDirectives)
	if c := f.CheckJsDirective; c != nil {
		fmt.Fprintf(b, "checkjs %t %d %d\n", c.Enabled, c.Range.Pos(), c.Range.End())
	}
	for _, d := range f.CommentDirectives {
		fmt.Fprintf(b, "directive %d %d %d\n", d.Kind, d.Loc.Pos(), d.Loc.End())
	}
	for _, p := range f.Pragmas {
		fmt.Fprintf(b, "pragma %d %d %d %s", p.Kind, p.Pos(), p.End(), p.Name)
		for _, name := range []string{"factory", "types", "lib", "path", "resolution-mode", "preserve", "no-default-lib"} {
			if a, ok := p.Args[name]; ok {
				fmt.Fprintf(b, " %s %d %d", name, a.Pos(), a.End())
				quote(b, a.Value)
			}
		}
		b.WriteByte('\n')
	}
}

func jsdoc(b *strings.Builder, f *ast.SourceFile) {
	if f.ScriptKind != core.ScriptKindJS && f.ScriptKind != core.ScriptKindJSX {
		return
	}
	var visit func(n *ast.Node) bool
	visit = func(n *ast.Node) bool {
		if n.Flags&ast.NodeFlagsHasJSDoc != 0 {
			for _, d := range n.JSDoc(f) {
				tree(b, d, 0, n)
			}
		}
		return n.ForEachChild(visit)
	}
	visit(f.AsNode())
}

type section struct {
	name string
	text string
}

func dump(path string) (sections []section, nodes int, failure any) {
	defer func() {
		if r := recover(); r != nil {
			failure = r
		}
	}()
	f := parse(path, read(path))
	var t, d, s, j strings.Builder
	tree(&t, f.AsNode(), 0, nil)
	diagnostics(&d, "P", f.Diagnostics())
	diagnostics(&d, "JS", f.JSDiagnostics())
	diagnostics(&d, "JD", f.JSDocDiagnostics())
	fields(&s, f)
	jsdoc(&j, f)
	return []section{{"T", t.String()}, {"D", d.String()}, {"F", s.String()}, {"J", j.String()}}, strings.Count(t.String(), "\n"), nil
}

func lines(path string) []string {
	return strings.Fields(read(path))
}

func split(out string, dirs []string) {
	for _, dir := range dirs {
		check(filepath.WalkDir(dir, func(path string, e os.DirEntry, err error) error {
			check(err)
			if e.IsDir() {
				return nil
			}
			rel, err := filepath.Rel(dir, path)
			check(err)
			base := filepath.Join(out, filepath.Base(dir), strings.NewReplacer("/", "~", " ", "_").Replace(rel))
			func() {
				defer func() {
					if r := recover(); r != nil {
						fmt.Fprintf(os.Stderr, "%s: %v\n", rel, r)
					}
				}()
				_, _, _, _, err = testrunner.ParseTestFilesAndSymlinks(read(path), path, func(name string, content string, _ map[string]string) (int, error) {
					// A unit name may be absolute, climb out of the case, or repeat; keep its base name, which picks the script kind.
					clean := strings.ReplaceAll(filepath.Clean("/"+strings.ReplaceAll(name, " ", "_")), "/", "~")
					target := filepath.Join(base, clean[1:])
					for i := 2; ; i++ {
						if _, err := os.Stat(target); err != nil {
							break
						}
						target = filepath.Join(base, fmt.Sprintf("%d~%s", i, clean[1:]))
					}
					check(os.MkdirAll(base, 0o755))
					return 0, os.WriteFile(target, []byte(content), 0o644)
				})
				if err != nil {
					fmt.Fprintf(os.Stderr, "%s: %v\n", rel, err)
				}
			}()
			return nil
		}))
	}
}

func main() {
	args := os.Args[1:]
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	switch args[0] {
	case "split":
		split(args[1], args[2:])
	case "dump":
		sections, _, failure := dump(args[1])
		if failure != nil {
			fmt.Fprintln(out, "panic:", failure)
		}
		for _, s := range sections {
			fmt.Fprintf(out, "== %s\n%s", s.name, s.text)
		}
	case "hash":
		for _, path := range lines(args[1]) {
			sections, nodes, failure := dump(path)
			fmt.Fprint(out, path)
			if failure != nil {
				fmt.Fprintf(out, "\tpanic %v\n", failure)
				continue
			}
			for _, s := range sections {
				h := fnv.New64a()
				h.Write([]byte(s.text))
				fmt.Fprintf(out, "\t%s:%016x", s.name, h.Sum64())
			}
			fmt.Fprintf(out, "\t%d\n", nodes)
		}
	case "bench":
		var rounds int
		_, err := fmt.Sscan(args[2], &rounds)
		check(err)
		var paths, texts []string
		var size int
		for _, path := range lines(args[1]) {
			text := read(path)
			paths, texts, size = append(paths, path), append(texts, text), size+len(text)
		}
		best := time.Duration(1 << 62)
		nodes := 0
		for range rounds {
			nodes = 0
			start := time.Now()
			for i, text := range texts {
				nodes += parse(paths[i], text).NodeCount
			}
			best = min(best, time.Since(start))
		}
		var stats debug.GCStats
		debug.ReadGCStats(&stats)
		fmt.Fprintf(out, "files %d bytes %d nodes %d best_ms %.1f mb_per_s %.1f gcs %d\n", len(paths), size, nodes,
			float64(best.Microseconds())/1000, float64(size)/1e6/best.Seconds(), stats.NumGC)
	}
}
