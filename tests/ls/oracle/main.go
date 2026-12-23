// Prints what the reference's internal/astnav and the syntactic parts of internal/ls answer about files.
// tests/ls/dump.blood prints the same for tsb, and tests/ls/run.sh compares the two.
//
//	ls_oracle tokens|utilities|ranges LIST
//
// For each file that LIST names there is a line "== path", then a line for each run of positions, or each node, with the same
// answer. A line with "panic" stands for a panic; the file's other lines are printed all the same.
package main

import (
	"bufio"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/astnav"
	"github.com/microsoft/TypeScript/tsc/internal/core"
	"github.com/microsoft/TypeScript/tsc/internal/ls"
	"github.com/microsoft/TypeScript/tsc/internal/ls/lsutil"
	"github.com/microsoft/TypeScript/tsc/internal/parser"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
)

var out = bufio.NewWriterSize(os.Stdout, 1<<20)

func show(n *ast.Node) string {
	if n == nil {
		return "nil"
	}
	return fmt.Sprintf("%s %d %d", strings.TrimPrefix(n.Kind.String(), "Kind"), n.Pos(), n.End())
}

func try(f func() string) (s string) {
	defer func() {
		if recover() != nil {
			s = "panic"
		}
	}()
	return f()
}

// runs prints one line for consecutive positions with the same answer.
func runs(name string, size int, f func(pos int) string) {
	step := size/10000 + 1
	last := ""
	for pos := 0; pos <= size; pos += step {
		if s := try(func() string { return f(pos) }); s != last {
			fmt.Fprintf(out, "%s %d %s\n", name, pos, s)
			last = s
		}
	}
}

func visit(n *ast.Node, f func(*ast.Node)) {
	f(n)
	n.ForEachChild(func(c *ast.Node) bool { visit(c, f); return false })
}

var kinds = []ast.Kind{ast.KindOpenParenToken, ast.KindCloseParenToken, ast.KindOpenBraceToken, ast.KindCloseBraceToken, ast.KindOpenBracketToken,
	ast.KindSemicolonToken, ast.KindCommaToken, ast.KindEqualsGreaterThanToken, ast.KindDotToken, ast.KindElseKeyword, ast.KindWhileKeyword,
	ast.KindFunctionKeyword, ast.KindLessThanToken, ast.KindDefaultKeyword}

func main() {
	list, err := os.ReadFile(os.Args[2])
	if err != nil {
		panic(err)
	}
	for _, path := range strings.Fields(string(list)) {
		data, err := os.ReadFile(path)
		if err != nil {
			panic(err)
		}
		text := string(data)
		name := tspath.ToRootedFilePath(path, "/")
		file := parser.ParseSourceFile(ast.SourceFileParseOptions{FileName: name}, text, core.EnsureScriptKindFromFileName(name))
		fmt.Fprintf(out, "== %s\n", path)
		out.Flush() // so that the last name says which file crashed
		if os.Args[1] == "tokens" {
			runs("at", len(text), func(pos int) string { return show(astnav.GetTokenAtPosition(file, pos)) })
			runs("touching", len(text), func(pos int) string { return show(astnav.GetTouchingToken(file, pos)) })
			runs("name", len(text), func(pos int) string { return show(astnav.GetTouchingPropertyName(file, pos)) })
			runs("before", len(text), func(pos int) string { return show(astnav.FindPrecedingToken(file, pos)) })
			runs("before-nodoc", len(text), func(pos int) string { return show(astnav.FindPrecedingTokenEx(file, pos, nil, true)) })
			runs("next", len(text), func(pos int) string {
				return show(astnav.FindNextToken(astnav.GetTokenAtPosition(file, pos), file.AsNode(), file))
			})
			visit(file.AsNode(), func(n *ast.Node) {
				if n.Flags&ast.NodeFlagsReparsed != 0 || ast.IsTokenKind(n.Kind) {
					return
				}
				for _, k := range kinds {
					if s := try(func() string { return show(astnav.FindChildOfKind(n, k, file)) }); s != "nil" {
						fmt.Fprintf(out, "child %s: %s\n", show(n), s)
					}
				}
			})
			continue
		}
		if os.Args[1] == "ranges" {
			service, file := ls.OracleService(tspath.ToRootedFilePath("/"+filepath.Base(path), "/"), text)
			if file == nil {
				fmt.Fprintln(out, "not in the program")
				continue
			}
			for _, both := range []bool{false, true} {
				for _, line := range strings.Split(try(func() string { return strings.Join(ls.OracleFoldingRanges(service, file, both), "\n") }), "\n") {
					fmt.Fprintf(out, "fold %t %s\n", both, line)
				}
			}
			runs("highlights", len(text), func(pos int) string {
				return ls.OracleHighlights(service, astnav.GetTouchingPropertyName(file, pos), file)
			})
			runs("selection", len(text), func(pos int) string { return ls.OracleSelection(service, file, pos) })
			continue
		}
		runs("comment", len(text), func(pos int) string {
			if r := ls.OracleInComment(file, pos, astnav.GetTokenAtPosition(file, pos)); r != nil {
				return fmt.Sprintf("%d %d", r.Pos(), r.End())
			}
			return "nil"
		})
		runs("string", len(text), func(pos int) string { return fmt.Sprint(ls.IsInString(file, pos, astnav.FindPrecedingToken(file, pos))) })
		runs("type-arguments", len(text), func(pos int) string {
			called, n := ls.OracleTypeArguments(astnav.FindPrecedingToken(file, pos), file)
			return fmt.Sprintf("%s %d", show(called), n)
		})
		runs("location", len(text), func(pos int) string {
			n := astnav.GetTouchingPropertyName(file, pos)
			return show(ls.OracleAdjustedLocation(n, false, file)) + " " + show(ls.OracleAdjustedLocation(n, true, file)) +
				fmt.Sprintf(" %d", ls.OracleMeaning(n))
		})
		visit(file.AsNode(), func(n *ast.Node) {
			if n.Flags&ast.NodeFlagsReparsed != 0 || ast.IsTokenKind(n.Kind) {
				return
			}
			fmt.Fprintf(out, "%s: %s; %s; %s; %s;", show(n), try(func() string { return fmt.Sprint(lsutil.IsCompletedNode(n, file)) }),
				try(func() string { return show(lsutil.GetFirstToken(n, file)) }), try(func() string { return show(lsutil.GetLastToken(n, file)) }),
				try(func() string { return show(lsutil.GetLastChild(n, file)) }))
			if n.Flags&ast.NodeFlagsJSDoc == 0 {
				fmt.Fprint(out, try(func() string {
					s := ""
					for _, c := range ls.OracleChildren(n, file) {
						s += " " + strings.TrimPrefix(c.Kind.String(), "Kind")
						if n.Parent != nil {
							if l := ls.OracleContainingList(c, file); l != nil {
								s += fmt.Sprintf("[%d", l.Pos())
							}
						}
					}
					return s
				}))
			}
			fmt.Fprintln(out)
		})
	}
	out.Flush()
}
