// Compiled into internal/ls of the reference by tests/ls/run.sh, for main.go to reach what the package keeps to itself.
package ls

import (
	"context"
	"fmt"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/bundled"
	"github.com/microsoft/TypeScript/tsc/internal/compiler"
	"github.com/microsoft/TypeScript/tsc/internal/core"
	"github.com/microsoft/TypeScript/tsc/internal/ls/lsconv"
	"github.com/microsoft/TypeScript/tsc/internal/lsp/lsproto"
	"github.com/microsoft/TypeScript/tsc/internal/tsoptions"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
	"github.com/microsoft/TypeScript/tsc/internal/vfs/vfstest"
)

func OracleChildren(n *ast.Node, f *ast.SourceFile) []*ast.Node { return getChildrenFromNonJSDocNode(n, f) }

func OracleInComment(f *ast.SourceFile, pos int, token *ast.Node) *ast.CommentRange { return isInComment(f, pos, token) }

func OracleTypeArguments(token *ast.Node, f *ast.SourceFile) (*ast.Node, int) {
	if info := getPossibleTypeArgumentsInfo(token, f); info != nil {
		return info.called, info.nTypeArguments
	}
	return nil, 0
}

func OracleContainingList(n *ast.Node, f *ast.SourceFile) *ast.NodeList { return findContainingList(n, f) }

func OracleAdjustedLocation(n *ast.Node, forRename bool, f *ast.SourceFile) *ast.Node {
	return getAdjustedLocation(n, forRename, f)
}

func OracleMeaning(n *ast.Node) int { return int(getMeaningFromLocation(n)) }

// OracleService answers about a program of one bound file, without the library.
func OracleService(name tspath.RootedFilePath, text string) (*LanguageService, *ast.SourceFile) {
	fs := vfstest.FromMap(map[string]string{name.AsString(): text}, tspath.CaseSensitive)
	options := &core.CompilerOptions{NoLib: core.TSTrue, NoResolve: core.TSTrue, AllowJs: core.TSTrue, Types: []string{}}
	program, err := compiler.NewProgram(context.Background(), compiler.ProgramOptions{
		Config: tsoptions.NewParsedCommandLine(options, []tspath.RootedFilePath{name}, nil, "/", tspath.CaseSensitive),
		Host:   compiler.NewCompilerHost(fs, bundled.LibPath(), nil, nil, nil),
	})
	if err != nil {
		panic(err)
	}
	program.BindSourceFiles()
	lines := lsconv.ComputeLSPLineStarts(text)
	converters := lsconv.NewConverters(lsproto.PositionEncodingKindUTF8, func(tspath.RootedFilePath) *lsconv.LSPLineMap { return lines })
	return &LanguageService{program: program, converters: converters}, program.GetSourceFile(name)
}

func showRange(r lsproto.Range) string {
	return fmt.Sprintf("%d:%d-%d:%d", r.Start.Line, r.Start.Character, r.End.Line, r.End.Character)
}

func OracleHighlights(l *LanguageService, n *ast.Node, f *ast.SourceFile) string {
	s := ""
	for _, h := range l.getSyntacticDocumentHighlights(n, f) {
		s += " " + showRange(h.Range)
	}
	return s
}

func OracleFoldingRanges(l *LanguageService, f *ast.SourceFile, both bool) []string {
	caps := &lsproto.ResolvedClientCapabilities{}
	caps.TextDocument.FoldingRange.LineFoldingOnly = both
	caps.TextDocument.FoldingRange.FoldingRange.CollapsedText = both
	ctx := lsproto.WithClientCapabilities(context.Background(), caps)
	r, err := l.ProvideFoldingRange(ctx, lsconv.FileNameToDocumentURI(f.FileName()))
	if err != nil {
		panic(err)
	}
	var out []string
	for _, x := range *r.FoldingRanges {
		kind, text := "", ""
		if x.Kind != nil {
			kind = string(*x.Kind)
		}
		if x.CollapsedText != nil {
			text = *x.CollapsedText
		}
		out = append(out, fmt.Sprintf("%d:%d-%d:%d %s %s", x.StartLine, *x.StartCharacter, x.EndLine, *x.EndCharacter, kind, text))
	}
	return out
}

// OracleSelection gives the innermost range, how many there are, and a hash of them all.
func OracleSelection(l *LanguageService, f *ast.SourceFile, pos int) string {
	first := ""
	count, hash := 0, uint32(2166136261)
	for r := getSmartSelectionRange(l, f, pos); r != nil; r = r.Parent {
		if count == 0 {
			first = showRange(r.Range)
		}
		count++
		for _, x := range []uint32{r.Range.Start.Line, r.Range.Start.Character, r.Range.End.Line, r.Range.End.Character} {
			hash = (hash ^ x) * 16777619
		}
	}
	return fmt.Sprintf("%s %d %d", first, count, hash)
}
