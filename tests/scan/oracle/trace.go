// Records every public scanner call of the reference implementation. Compiled into the reference's scanner package
// by the overlay instrument.py writes; see replay.blood for the consumer of the format.
package scanner

import (
	"encoding/binary"
	"fmt"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/diagnostics"
)

type traceError struct {
	code, pos, length int
	args              []string
}

type Tracer struct {
	Out    []byte
	owner  *Scanner
	depth  int
	marks  int
	errors []traceError
	// Token starts at which a regular expression literal was scanned.
	RegExps []int
}

// Trace is nil unless the oracle is recording.
var Trace *Tracer

func b2i(b bool) int {
	if b {
		return 1
	}
	return 0
}

func (t *Tracer) u32(v int)    { t.Out = binary.LittleEndian.AppendUint32(t.Out, uint32(v)) }
func (t *Tracer) str(s string) { t.u32(len(s)); t.Out = append(t.Out, s...) }

// BeginFile starts a record; only `s` (or, when nil, the first scanner used) is traced.
func (t *Tracer) BeginFile(name string, text string, s *Scanner) {
	t.Out = append(t.Out, 'F')
	t.str(name)
	t.str(text)
	t.owner, t.depth, t.marks, t.errors, t.RegExps = s, 0, 0, t.errors[:0], t.RegExps[:0]
}

func (t *Tracer) EndFile() { t.Out = append(t.Out, 0); t.owner = nil }

func (t *Tracer) Attach(s *Scanner) { t.owner = s }

func (t *Tracer) owns(s *Scanner) bool {
	if t == nil {
		return false
	}
	if t.owner == nil {
		t.owner = s
	}
	return t.owner == s
}

func (t *Tracer) begin(s *Scanner) bool {
	if !t.owns(s) {
		return false
	}
	t.depth++
	return true
}

func (t *Tracer) mark(s *Scanner) ScannerState {
	state := s.ScannerState
	state.traceID = t.marks
	t.marks++
	t.Out = append(t.Out, 9)
	t.u32(state.traceID)
	return state
}

func (t *Tracer) report(m *diagnostics.Message, pos, length int, args []any) {
	e := traceError{code: int(m.Code()), pos: pos, length: length}
	for _, a := range args {
		e.args = append(e.args, fmt.Sprint(a))
	}
	t.errors = append(t.errors, e)
}

func fnv(s string) uint64 {
	h := uint64(14695981039346656037)
	for i := range len(s) {
		h = (h ^ uint64(s[i])) * 1099511628211
	}
	return h
}

func (t *Tracer) end(s *Scanner, op byte, arg int) {
	t.depth--
	if t.depth > 0 {
		return
	}
	t.Out = append(t.Out, op)
	t.u32(arg)
	if op < 20 {
		return
	}
	if s.token == ast.KindRegularExpressionLiteral && op == 25 {
		t.RegExps = append(t.RegExps, s.tokenStart)
	}
	t.Out = binary.LittleEndian.AppendUint16(t.Out, uint16(s.token))
	t.u32(s.fullStartPos)
	t.u32(s.tokenStart)
	t.u32(s.pos)
	t.u32(int(s.tokenFlags))
	t.u32(len(s.tokenValue))
	t.Out = binary.LittleEndian.AppendUint64(t.Out, fnv(s.tokenValue))
	t.u32(len(s.commentDirectives))
	if n := len(s.commentDirectives); n > 0 {
		d := s.commentDirectives[n-1]
		t.u32(d.Loc.Pos())
		t.u32(d.Loc.End())
		t.u32(int(d.Kind))
	}
	t.u32(len(t.errors))
	for _, e := range t.errors {
		t.u32(e.code)
		t.u32(e.pos)
		t.u32(e.length)
		t.u32(len(e.args))
		for _, a := range e.args {
			t.str(a)
		}
	}
	t.errors = t.errors[:0]
}

// Positions records the stateless helpers at `pos`: comment ranges, trivia skipping and "can a JSDoc tag follow".
func (t *Tracer) Positions(f *ast.NodeFactory, text string, pos int) {
	for i, seq := range []func(func(ast.CommentRange) bool){GetLeadingCommentRanges(f, text, pos), GetTrailingCommentRanges(f, text, pos)} {
		t.Out = append(t.Out, byte(40+i))
		t.u32(pos)
		var all []ast.CommentRange
		seq(func(c ast.CommentRange) bool { all = append(all, c); return true })
		t.u32(len(all))
		for _, c := range all {
			t.u32(c.Pos())
			t.u32(c.End())
			t.u32(int(c.Kind))
			t.u32(b2i(c.HasTrailingNewLine))
		}
	}
	for o := range 8 {
		t.Out = append(t.Out, 42)
		t.u32(pos)
		t.u32(o)
		t.u32(SkipTriviaEx(text, pos, &SkipTriviaOptions{StopAfterLineBreak: o&1 != 0, StopAtComments: o&2 != 0, InJSDoc: o&4 != 0}))
	}
}

func (t *Tracer) CanFollow(s *Scanner) {
	t.Out = append(t.Out, 35)
	t.u32(b2i(s.CanFollowJSDocAt()))
}
