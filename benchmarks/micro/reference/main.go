// The reference's side of the stage benchmarks: the same work as ../main.blood, done by the reference's own packages.
// benchmarks/micro.py builds it with `go build -overlay`, so the reference checkout is never changed.
//
//	stages STAGE LIST ROUNDS
//
// Prints one JSON object: what the stage counted, a checksum over its results, and the time of every round.
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"time"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/core"
	"github.com/microsoft/TypeScript/tsc/internal/parser"
	"github.com/microsoft/TypeScript/tsc/internal/scanner"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
)

type file struct {
	path, text string
	variant    core.LanguageVariant
}

type result struct {
	Stage    string  `json:"stage"`
	Files    int     `json:"files"`
	Bytes    int     `json:"bytes"`
	Count    uint64  `json:"count"`
	Checksum uint64  `json:"checksum"`
	Rounds   []int64 `json:"rounds_ns"`
}

// endsExpression says whether a `/` after this token divides. The parser knows; this guess is the same on both sides.
func endsExpression(k ast.Kind) bool {
	switch k {
	case ast.KindIdentifier, ast.KindNumericLiteral, ast.KindBigIntLiteral, ast.KindStringLiteral,
		ast.KindRegularExpressionLiteral, ast.KindNoSubstitutionTemplateLiteral, ast.KindTemplateTail,
		ast.KindCloseParenToken, ast.KindCloseBracketToken, ast.KindCloseBraceToken,
		ast.KindThisKeyword, ast.KindSuperKeyword:
		return true
	}
	return false
}

// lex scans a file to its end and re-scans regular expressions and template parts as the parser would.
func lex(s *scanner.Scanner, f file, visit func(kind ast.Kind, end int)) uint64 {
	s.Reset()
	s.SetText(f.text)
	s.SetLanguageVariant(f.variant)
	count := uint64(0)
	previous := ast.KindUnknown
	depth := 0
	var templates []int
	for {
		kind := s.Scan()
		switch kind {
		case ast.KindSlashToken, ast.KindSlashEqualsToken:
			if !endsExpression(previous) {
				kind = s.ReScanSlashToken()
			}
		case ast.KindOpenBraceToken:
			depth++
		case ast.KindTemplateHead:
			templates = append(templates, depth)
		case ast.KindCloseBraceToken:
			if len(templates) > 0 && templates[len(templates)-1] == depth {
				kind = s.ReScanTemplateToken(false)
				if kind == ast.KindTemplateTail {
					templates = templates[:len(templates)-1]
				}
			} else {
				depth--
			}
		}
		count++
		if visit != nil {
			visit(kind, s.TokenEnd())
		}
		if kind == ast.KindEndOfFile {
			return count
		}
		previous = kind
	}
}

func mix(sum, x uint64) uint64 {
	y := (sum ^ x) * 0x9e3779b97f4a7c15
	return y ^ y>>32
}

func parse(f file) *ast.SourceFile {
	name := tspath.ToRootedFilePath(f.path, "/")
	return parser.ParseSourceFile(ast.SourceFileParseOptions{FileName: name}, f.text, core.EnsureScriptKindFromFileName(name))
}

// walk adds every node under n: kind, start and end, parents before children.
func walk(n *ast.Node, count, sum *uint64) {
	*count++
	*sum = mix(*sum, uint64(n.Kind))
	*sum = mix(*sum, uint64(uint32(n.Pos()))<<32|uint64(uint32(n.End())))
	n.ForEachChild(func(c *ast.Node) bool {
		walk(c, count, sum)
		return false
	})
}

var sink *ast.SourceFile

func check(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func main() {
	stage, list := os.Args[1], os.Args[2]
	var rounds int
	_, err := fmt.Sscan(os.Args[3], &rounds)
	check(err)
	names, err := os.ReadFile(list)
	check(err)
	r := result{Stage: stage}
	var files []file
	for _, path := range strings.Fields(string(names)) {
		data, err := os.ReadFile(path)
		check(err)
		f := file{path: path, text: strings.TrimPrefix(string(data), "\xef\xbb\xbf")}
		if strings.HasSuffix(path, "x") {
			f.variant = core.LanguageVariantJSX
		}
		files = append(files, f)
		r.Bytes += len(f.text)
	}
	r.Files = len(files)
	switch stage {
	case "lex":
		s := scanner.NewScanner()
		sum := uint64(0)
		for _, f := range files {
			lex(s, f, func(kind ast.Kind, end int) {
				sum = mix(sum, uint64(kind)<<32|uint64(end))
			})
		}
		r.Checksum = sum
		for range rounds {
			r.Count = 0
			start := time.Now()
			for _, f := range files {
				r.Count += lex(s, f, nil)
			}
			r.Rounds = append(r.Rounds, time.Since(start).Nanoseconds())
		}
	case "parse":
		sum := uint64(0)
		for _, f := range files {
			walk(parse(f).AsNode(), &r.Count, &sum)
		}
		r.Checksum = sum
		for range rounds {
			start := time.Now()
			for _, f := range files {
				sink = parse(f)
			}
			r.Rounds = append(r.Rounds, time.Since(start).Nanoseconds())
		}
	default:
		check(fmt.Errorf("no stage named %s", stage))
	}
	check(json.NewEncoder(os.Stdout).Encode(r))
}
