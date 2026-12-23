// The scanner oracle: drives the reference scanner and writes a trace that tests/scan/replay.blood replays.
//
//	scantrace -mode parse|raw|fuzz|regex|nodes -o OUT [-seed N] [-count N] [-files LIST] [FILES...]
//
// parse runs the reference parser over each file (as its own kind, as TSX and as JS), so every re-scan happens where a
// real parse does it; each regular expression literal is then checked with error reporting at several targets, the way
// the checker does. raw scans each file start to end with trivia kept and skipped, and queries the comment helpers.
// fuzz mutates windows of the files and drives the scanner with random operations; regex generates literals. nodes parses
// each file (as its own kind and as JS) and records what the package says about every node: where its first token starts,
// where an error about it goes, its text and its JSDoc comment.
package main

import (
	"bufio"
	"encoding/binary"
	"flag"
	"fmt"
	"math/rand"
	"os"
	"strings"
	"unicode/utf8"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/core"
	"github.com/microsoft/TypeScript/tsc/internal/parser"
	"github.com/microsoft/TypeScript/tsc/internal/scanner"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
)

var (
	out *bufio.Writer
	t   = &scanner.Tracer{}
)

func flush() {
	if _, err := out.Write(t.Out); err != nil {
		panic(err)
	}
	t.Out = t.Out[:0]
}

func parse(name, text string, kind core.ScriptKind) {
	scanner.Trace = t
	t.BeginFile(fmt.Sprintf("%s [parse %v]", name, kind), text, nil)
	parser.ParseSourceFile(ast.SourceFileParseOptions{FileName: tspath.RootedFilePath("/a.ts")}, text, kind)
	regexps := append([]int(nil), t.RegExps...)
	variant := core.LanguageVariantStandard
	if kind != core.ScriptKindTS {
		variant = core.LanguageVariantJSX
	}
	for _, pos := range regexps {
		for _, target := range []core.ScriptTarget{core.ScriptTargetNone, core.ScriptTargetES5, core.ScriptTargetES2018, core.ScriptTargetES2022, core.ScriptTargetES2024} {
			checkRegExp(text, pos, variant, target)
		}
	}
	t.EndFile()
	flush()
}

func newScanner(text string, variant core.LanguageVariant) *scanner.Scanner {
	s := scanner.NewScanner()
	t.Attach(s)
	s.Reset()
	s.SetText(text)
	s.SetLanguageVariant(variant)
	return s
}

func checkRegExp(text string, pos int, variant core.LanguageVariant, target core.ScriptTarget) {
	s := newScanner(text, variant)
	s.SetScriptTarget(target)
	s.ResetTokenState(pos)
	s.Scan()
	s.ReScanSlashToken(true)
}

func raw(name, text string, f *ast.NodeFactory) {
	scanner.Trace = t
	for mode := range 4 {
		t.BeginFile(fmt.Sprintf("%s [raw %d]", name, mode), text, nil)
		s := newScanner(text, core.LanguageVariant(mode&1))
		s.SetSkipTrivia(mode&2 != 0)
		for s.Scan() != ast.KindEndOfFile {
			if mode == 2 {
				t.Positions(f, text, s.TokenFullStart())
			}
		}
		t.EndFile()
	}
	flush()
}

var pieces = []string{
	"\n", "\r", "\r\n", " ", "\t", "\v", "\f", "\u2028", "\u2029", "\u0085", "\u00a0", "\ufeff", "\u3000", "\u180e", "\u200b",
	"//", "/*", "/**", "*/", "* ", "@ts-ignore", "// @ts-expect-error", "/* @ts-ignore */", "@deprecated ", "@see", "{@link x}", "@linkcode*",
	"'", "\"", "`", "${", "}", "\\", "\\\n", "\\\r\n", "\\u", "\\u{", "\\u{61}", "\\u0061", "\\u{110000}", "\\u{1F600", "\\ud83d", "\\ude00", "\\u{d83d}", "\\u{de00}", "\\x", "\\x4", "\\x41",
	"\\0", "\\01", "\\08", "\\377", "\\477", "\\8", "\\9", "\\b\\t\\n\\v\\f\\r", "\\\u2028", "\\é", "\\😀",
	"0", "00", "01", "08", "0777", "09.5", "0_1", "1_", "1__0", "1_000", "0x", "0xFf", "0x_1", "0XaB_c", "0b", "0b102", "0b11n", "0o", "0o78", "0O17n", "1n", "1e", "1e+", "1e5", "1E-7", "1e5n", "1.5n", ".5", ".5_5", "5.", "1..a", "123456789012345678901234567890", "0x123456789ABCDEFabcdef", "1e21", "1e400", "0.0000001", "3in", "1_000.50_0e1_0", "-010", "0b1_", "0xn", "99999999999999999999n",
	"abc", "été", "中文", "\U00020000", "\U0001F600", "a\\u0062c", "\\u{61}bc", "clas\\u0073", "$", "_", "#", "#a", "#!", "#\\u0061", "#é", "@", "class", "constructor", "of", "source", "a-b", "-", "a\u200cb", "\u200d",
	"<<<<<<< x\n", "\n<<<<<<< HEAD\na\n=======\nb\n>>>>>>> x\n", "\n||||||| b\n=======\n>>>>>>> c\n", "\n=======\n", "=======", "\u2028>>>>>>> ", "\n<<<<<<<",
	"<", ">", "</", "</*", "<=", "<<", "<<=", ">>", ">=", ">>=", ">>>", ">>>=", "=", "==", "===", "=>", "!", "!=", "!==", "&", "&&", "&&=", "&=", "|", "||", "||=", "|=", "^", "^=", "~", "?", "??", "??=", "?.", "?.5", "...", "..", ".", "*", "**", "**=", "*=", "/", "/=", "+", "++", "+=", "--", "-=", "%", "%=", "(", ")", "[", "]", "{", ";", ",", ":",
	"\x00", "\x80", "\xff", "\xc3", "\xe2\x80", "\xed\xa0\x80", "\xf0\x9f\x98", "�", "/re[/]g/dgimsuvy", "/a(?<b>c)\\k<b>/u", "/(/", "/[/",
}

func mutate(r *rand.Rand, text string) string {
	size := []int{12, 40, 150, 600}[r.Intn(4)]
	if len(text) > size {
		at := r.Intn(len(text) - size)
		text = text[at : at+size]
	}
	for range r.Intn(8) {
		at := r.Intn(len(text) + 1)
		switch r.Intn(5) {
		case 0:
			end := min(len(text), at+r.Intn(4))
			text = text[:at] + text[end:]
		case 1:
			text = text[:at] + string([]byte{byte(r.Intn(256))}) + text[at:]
		default:
			p := pieces[r.Intn(len(pieces))]
			text = text[:at] + p + text[at:]
		}
	}
	return text
}

func soup(r *rand.Rand) string {
	var sb strings.Builder
	for range 1 + r.Intn(12) {
		sb.WriteString(pieces[r.Intn(len(pieces))])
	}
	return sb.String()
}

// The reference crashes on a few regular expressions, such as a backslash before U+2028. Those cases are left out.
func dropCrash(from int) {
	if r := recover(); r != nil {
		t.Out = t.Out[:from]
	}
}

func fuzz(r *rand.Rand, name, text string, f *ast.NodeFactory) {
	defer dropCrash(len(t.Out))
	if r.Intn(3) == 0 {
		text = soup(r)
	} else {
		text = mutate(r, text)
	}
	scanner.Trace = t
	t.BeginFile(fmt.Sprintf("%s [fuzz]", name), text, nil)
	s := newScanner(text, core.LanguageVariant(r.Intn(2)))
	s.SetScriptTarget([]core.ScriptTarget{0, 1, 5, 9, 11, 12, 99}[r.Intn(7)])
	s.SetSkipTrivia(r.Intn(4) != 0)
	style := r.Intn(4) // 0: tokens, 1: jsx heavy, 2: jsdoc heavy, 3: anything
	jsdocSkip := false
	var marks []scanner.ScannerState
	// A JSDoc comment is scanned as if the text ended with it, and then rewound.
	var outside *scanner.ScannerState
	leave := func() {
		s.SetText(text)
		s.Rewind(*outside)
		outside, marks = nil, nil
	}
	for range 3*len(text) + 20 {
		k := s.Token()
		p := r.Intn(100)
		// Always scan after something that may not advance.
		switch {
		case k == ast.KindSlashToken || k == ast.KindSlashEqualsToken:
			if p < 70 {
				s.ReScanSlashToken(p < 50)
			}
		case k == ast.KindCloseBraceToken && p < 40:
			s.ReScanTemplateToken(p < 20)
		case (k == ast.KindNoSubstitutionTemplateLiteral || k == ast.KindTemplateHead) && p < 40:
			s.ReScanTemplateToken(p < 20)
		case k == ast.KindGreaterThanToken && p < 60:
			s.ReScanGreaterThanToken()
		case k == ast.KindLessThanLessThanToken && p < 50:
			s.ReScanLessThanToken()
		case k == ast.KindQuestionQuestionToken && p < 50:
			s.ReScanQuestionToken()
		case k == ast.KindAsteriskEqualsToken && p < 50:
			s.ReScanAsteriskEqualsToken()
		case k == ast.KindPrivateIdentifier && p < 30:
			s.ReScanHashToken()
		case k >= ast.KindIdentifier && p < 30:
			s.ScanJsxIdentifier()
		}
		if s.Token() == ast.KindEndOfFile {
			if outside == nil {
				break
			}
			leave()
		}
		q := r.Intn(100)
		switch {
		case q < 4:
			marks = append(marks, s.Mark())
		case q < 6 && len(marks) > 0 && r.Intn(3) == 0:
			s.Rewind(marks[len(marks)-1])
			marks = marks[:len(marks)-1]
		case q < 7:
			jsdocSkip = !jsdocSkip
			s.SetSkipJSDocLeadingAsterisks(jsdocSkip)
		case q < 9:
			t.CanFollow(s)
		case q < 11:
			t.Positions(f, text, s.TokenFullStart())
		case q < 12:
			t.Positions(f, text, s.TokenEnd())
		case q < 14 && outside == nil:
			state := s.Mark()
			outside, marks = &state, nil
			from := r.Intn(len(text) + 1)
			s.SetText(text[:from+r.Intn(len(text)-from+1)])
			s.ResetPos(from)
		case q < 14:
			leave()
		}
		jsx := style == 1 && q > 40 || style == 3 && q > 80
		jsdoc := style == 2 && q > 20 || style == 3 && q > 60
		switch {
		case jsx && p < 40:
			s.ScanJsxTokenEx(p < 30)
		case jsx && p < 50:
			s.ReScanJsxToken(p < 45)
		case jsx && p < 70:
			s.ScanJsxAttributeValue()
		case jsx && p < 75:
			s.ReScanJsxAttributeValue()
		case jsdoc && p < 50:
			s.ScanJSDocToken()
		case jsdoc && p < 90:
			s.ScanJSDocCommentTextToken(p < 60)
		default:
			s.Scan()
		}
	}
	t.EndFile()
	if len(t.Out) > 1<<20 {
		flush()
	}
}

var regexAtoms = []string{
	"a", "z", "0", "9", "_", ".", "é", "😀", "\u2028", "-", "&", "&&", "&&&", "--", "|", "^", "$", ",", "=", "!", "<", ">", ":", ":::", "#", "~~", "%", "@@", "`", ";", " ", "/", "\xff",
	"\\d", "\\D", "\\w", "\\s", "\\b", "\\B", "\\0", "\\1", "\\2", "\\12", "\\012", "\\8", "\\99999999999999999999", "\\cA", "\\c1", "\\c", "\\x41", "\\x4", "\\u0041", "\\u{41}", "\\u{110000}", "\\u004", "\\ud83d\\ude00", "\\ud83d", "\\u{d83d}\\u{de00}", "\\-", "\\/", "\\a", "\\é", "\\😀", "\\$", "\\]", "\\&", "\\#",
	"\\k<a>", "\\k<b>", "\\k<abd>", "\\k<", "\\k", "\\k<1>", "\\k<\\u0061>", "\\k<\\u{61}>", "\\k<\\ud835\\udc9c>", "\\q{ab|c}", "\\q{a}", "\\q{|}", "\\q", "\\q{",
	"\\p{L}", "\\p{Lx}", "\\P{Lu}", "\\p{Script=Greek}", "\\p{Script=Grek}", "\\p{sc=Greekk}", "\\p{scx=Latin}", "\\p{Scrip=Greek}", "\\p{gc=Lu}", "\\p{gc=Lv}", "\\p{=}", "\\p{}", "\\p{gc=}", "\\p{RGI_Emoji}", "\\P{RGI_Emoji}", "\\p{Emoji_Presentatio}", "\\p{ascii}", "\\p{Any}", "\\p", "\\p{", "\\P{Uppercase_Lettr}", "\\p{alpha}", "\\p{hex}",
	"*", "+", "?", "*?", "??", "{1}", "{1,}", "{1,2}", "{2,1}", "{002,1}", "{,1}", "{,}", "{,", "{", "{}", "{1", "{1,", "{a}", "}", "{10,9}", "{99999999999999999999,1}",
}

var regexGroups = []string{"(", "(?:", "(?=", "(?!", "(?<=", "(?<!", "(?<a>", "(?<b>", "(?<abc>", "(?<\\u0061>", "(?<\\ud835\\udc9c>", "(?<𝒜>", "(?<>", "(?<1>", "(?<a", "(?i:", "(?-i:", "(?i-m:", "(?ii:", "(?i-i:", "(?-:", "(?g:", "(?x:", "(?i", "(?ims-:", "(?é:"}

func genRegex(r *rand.Rand, depth int, sb *strings.Builder) {
	for range 1 + r.Intn(4) {
		switch k := r.Intn(12); {
		case k < 7 || depth > 3:
			sb.WriteString(regexAtoms[r.Intn(len(regexAtoms))])
		case k < 9:
			sb.WriteString(regexGroups[r.Intn(len(regexGroups))])
			genRegex(r, depth+1, sb)
			if r.Intn(15) != 0 {
				sb.WriteString(")")
			}
		case k == 9:
			sb.WriteString("|")
		default:
			genClass(r, depth, sb)
		}
	}
}

func genClass(r *rand.Rand, depth int, sb *strings.Builder) {
	sb.WriteString("[")
	if r.Intn(3) == 0 {
		sb.WriteString("^")
	}
	op := []string{"", "", "-", "--", "&&"}[r.Intn(5)]
	for i := range r.Intn(5) {
		if i > 0 {
			sb.WriteString(op)
		}
		if r.Intn(5) == 0 && depth < 4 {
			genClass(r, depth+1, sb)
		} else {
			sb.WriteString(regexAtoms[r.Intn(len(regexAtoms))])
		}
		if r.Intn(4) == 0 {
			sb.WriteString("-")
			sb.WriteString(regexAtoms[r.Intn(len(regexAtoms))])
		}
	}
	if r.Intn(20) != 0 {
		sb.WriteString("]")
	}
}

func regex(r *rand.Rand, i int) {
	defer dropCrash(len(t.Out))
	var sb strings.Builder
	sb.WriteString([]string{"", "x = ", "\n"}[r.Intn(3)])
	pos := sb.Len()
	sb.WriteString("/")
	genRegex(r, 0, &sb)
	if r.Intn(30) != 0 {
		sb.WriteString("/")
	}
	sb.WriteString([]string{"", "u", "v", "u", "v", "uv", "dgimsy", "gg", "x", "vi", "é", "s", "d"}[r.Intn(13)])
	sb.WriteString([]string{"", ";", "\nfoo", " \t;;  \n"}[r.Intn(4)])
	text := sb.String()
	scanner.Trace = t
	t.BeginFile(fmt.Sprintf("regex %d %q", i, text), text, nil)
	checkRegExp(text, pos, core.LanguageVariantStandard, []core.ScriptTarget{0, 1, 5, 9, 11, 12, 99}[r.Intn(7)])
	t.EndFile()
	if len(t.Out) > 1<<20 {
		flush()
	}
}

func put32(v int) { t.Out = binary.LittleEndian.AppendUint32(t.Out, uint32(v)) }

func putText(s string) {
	h := uint64(14695981039346656037)
	for i := range len(s) {
		h = (h ^ uint64(s[i])) * 1099511628211
	}
	put32(len(s))
	t.Out = binary.LittleEndian.AppendUint64(t.Out, h)
}

func putNode(n *ast.Node, op byte) {
	t.Out = append(t.Out, op)
	put32(int(n.Kind))
	put32(n.Pos())
	put32(n.End())
}

// CommentList panics for the kinds that have none.
func commentOf(n *ast.Node) (text string) {
	defer func() { _ = recover() }()
	return scanner.GetTextOfJSDocComment(n.CommentList())
}

// describe writes one node's record: operation 1 and the answers, or 2 when the reference panics.
func describe(f *ast.SourceFile, n *ast.Node, js bool) {
	from := len(t.Out)
	defer func() {
		if recover() != nil {
			t.Out = t.Out[:from]
			putNode(n, 2)
		}
	}()
	putNode(n, 1)
	put32(scanner.GetTokenPosOfNode(n, f, false))
	put32(scanner.GetTokenPosOfNode(n, f, js))
	r := scanner.GetErrorRangeForNode(f, n)
	put32(r.Pos())
	put32(r.End())
	putText(scanner.GetTextOfNode(n))
	putText(commentOf(n))
}

func nodes(name, text string, kind core.ScriptKind) {
	f := parser.ParseSourceFile(ast.SourceFileParseOptions{FileName: tspath.RootedFilePath(name)}, text, kind)
	js := kind == core.ScriptKindJS || kind == core.ScriptKindJSX
	t.Out = append(t.Out, 'N')
	for _, s := range []string{name, text} {
		put32(len(s))
		t.Out = append(t.Out, s...)
	}
	put32(int(kind))
	var visit func(n *ast.Node) bool
	visit = func(n *ast.Node) bool {
		describe(f, n, js)
		// The JSDoc of TypeScript files is parsed on first use, which tsb's parser doesn't do.
		if js && n.Flags&ast.NodeFlagsHasJSDoc != 0 {
			for _, d := range n.JSDoc(f) {
				visit(d)
			}
		}
		n.ForEachChild(visit)
		return false
	}
	visit(f.AsNode())
	t.Out = append(t.Out, 0)
	flush()
}

func main() {
	mode := flag.String("mode", "parse", "parse, raw, fuzz, regex or nodes")
	outPath := flag.String("o", "", "trace file")
	seed := flag.Int64("seed", 1, "random seed (fuzz, regex)")
	count := flag.Int("count", 1, "cases per file (fuzz) or in total (regex)")
	list := flag.String("files", "", "a file that names one input per line, besides the arguments")
	flag.Parse()
	names := flag.Args()
	if *list != "" {
		data, err := os.ReadFile(*list)
		if err != nil {
			panic(err)
		}
		names = append(names, strings.Split(strings.TrimSpace(string(data)), "\n")...)
	}
	w, err := os.Create(*outPath)
	if err != nil {
		panic(err)
	}
	out = bufio.NewWriterSize(w, 1<<20)
	r := rand.New(rand.NewSource(*seed))
	f := ast.NewNodeFactory(ast.NodeFactoryHooks{})
	if *mode == "regex" {
		for i := range *count {
			regex(r, i)
		}
	}
	skipped := 0
	for _, name := range names {
		data, err := os.ReadFile(name)
		if err != nil {
			panic(err)
		}
		text := string(data)
		switch *mode {
		case "parse":
			own := core.GetScriptKindFromFileName(tspath.RootedFilePath(name))
			for _, kind := range []core.ScriptKind{core.ScriptKindTS, core.ScriptKindTSX, core.ScriptKindJS, core.ScriptKindJSON} {
				if kind != core.ScriptKindJSON || own == kind {
					parse(name, text, kind)
				}
			}
		case "raw":
			raw(name, text, f)
		case "nodes":
			text = strings.TrimPrefix(text, "\xef\xbb\xbf")
			if !utf8.ValidString(text) {
				skipped++
				continue
			}
			own := core.EnsureScriptKindFromFileName(tspath.RootedFilePath(name))
			nodes(name, text, own)
			if own != core.ScriptKindJS && own != core.ScriptKindJSON && !strings.HasSuffix(name, ".d.ts") {
				nodes(name, text, core.ScriptKindJS)
			}
		case "fuzz":
			for range *count {
				fuzz(r, name, text, f)
			}
		}
	}
	if skipped != 0 {
		fmt.Fprintf(os.Stderr, "%d files left out: not UTF-8, which tsb decodes before parsing\n", skipped)
	}
	flush()
	if err := out.Flush(); err != nil {
		panic(err)
	}
}
