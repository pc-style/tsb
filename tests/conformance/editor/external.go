// Lets the reference's editor tests talk to a language server in another process. build.sh adds this file to
// tsc/internal/testutil/lsptestutil, and patch.py makes the reference's own code call it.
package lsptestutil

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"testing/fstest"
	"time"

	"github.com/microsoft/TypeScript/tsc/internal/jsonrpc"
	"github.com/microsoft/TypeScript/tsc/internal/lsp"
	"github.com/microsoft/TypeScript/tsc/internal/lsp/lsproto"
)

var (
	// The language server, called with `--editor FILE`, where FILE is a Scene. Without it the tests run the reference's own server.
	serverCommand = os.Getenv("EDITOR_TEST_SERVER")
	// Where the scenes go, and events.jsonl: what happened in each test besides what it prints.
	outFolder = os.Getenv("EDITOR_TEST_OUT")
	// How long to wait for one answer.
	limit = parseLimit(os.Getenv("EDITOR_TEST_LIMIT"))
)

func parseLimit(text string) time.Duration {
	if d, err := time.ParseDuration(text); err == nil {
		return d
	}
	return time.Minute
}

// Scene is what a server has to know before the first message: the files in memory, and the test's options.
type Scene struct {
	CaseSensitive bool        `json:"case_sensitive"`
	Files         []SceneFile `json:"files"`
	Settings      []Setting   `json:"settings"`
}

type SceneFile struct {
	Name   string `json:"name"`
	Text   string `json:"text"`
	Target string `json:"target"`
}

type Setting struct {
	Name  string `json:"name"`
	Value string `json:"value"`
}

type event struct {
	Test string `json:"test"`
	Kind string `json:"kind"`
	Text string `json:"text"`
}

var eventsMu sync.Mutex

// Record notes something about a test for whoever runs it.
func Record(t testing.TB, kind string, text string) {
	if outFolder == "" {
		return
	}
	line, err := json.Marshal(event{t.Name(), kind, text})
	if err != nil {
		panic(err)
	}
	eventsMu.Lock()
	defer eventsMu.Unlock()
	f, err := os.OpenFile(filepath.Join(outFolder, "events.jsonl"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
	if err != nil {
		panic(err)
	}
	defer f.Close()
	if _, err := f.Write(append(line, '\n')); err != nil {
		panic(err)
	}
}

// IsExternal says whether the server is another process.
func IsExternal() bool { return serverCommand != "" }

// Unsupported ends a test that asks for more than a server in another process can give.
func Unsupported(t *testing.T, reason string) {
	Record(t, "unsupported", reason)
	t.SkipNow()
}

type external struct {
	// Closed when the server's output ends.
	dead chan struct{}
	// Closed when the server knows the user's settings.
	configured     chan struct{}
	configuredOnce sync.Once
	methods        sync.Map
}

func newScene(files map[string]any, settings map[string]string, caseSensitive bool) Scene {
	scene := Scene{CaseSensitive: caseSensitive, Files: []SceneFile{}, Settings: []Setting{}}
	for name, content := range files {
		switch content := content.(type) {
		case string:
			scene.Files = append(scene.Files, SceneFile{Name: name, Text: content})
		case []byte:
			scene.Files = append(scene.Files, SceneFile{Name: name, Text: string(content)})
		case *fstest.MapFile:
			scene.Files = append(scene.Files, SceneFile{Name: name, Target: string(content.Data)})
		default:
			panic(fmt.Sprintf("invalid file type %T", content))
		}
	}
	for name, value := range settings {
		scene.Settings = append(scene.Settings, Setting{name, value})
	}
	return scene
}

// NewClientFor is NewLSPClient, but starts the server that EDITOR_TEST_SERVER names if there is one.
func NewClientFor(
	t *testing.T, serverOpts lsp.ServerOptions, onServerRequest ServerRequestHandler, files map[string]any, settings map[string]string, caseSensitive bool,
) (*LSPClient, func() error) {
	if serverCommand == "" {
		return NewLSPClient(t, serverOpts, onServerRequest)
	}
	data, err := json.Marshal(newScene(files, settings, caseSensitive))
	if err != nil {
		t.Fatal(err)
	}
	scenePath := filepath.Join(outFolder, "scene.json")
	if err := os.WriteFile(scenePath, data, 0o644); err != nil {
		t.Fatal(err)
	}

	process := exec.Command(serverCommand, "--editor", scenePath)
	var stderr bytes.Buffer
	process.Stderr = &stderr
	// Projects are processes of their own, which may hold the pipes open after the server is gone.
	process.WaitDelay = 5 * time.Second
	toServer, err := process.StdinPipe()
	if err != nil {
		t.Fatal(err)
	}
	fromServer, err := process.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err := process.Start(); err != nil {
		t.Fatal(err)
	}

	ctx, cancel := context.WithCancel(t.Context())
	client := &LSPClient{
		inputWriter:     lsp.ToWriter(toServer),
		outputReader:    lsp.ToReader(fromServer),
		pendingRequests: make(map[jsonrpc.ID]chan *lsproto.ResponseMessage),
		ctx:             ctx,
		external:        &external{dead: make(chan struct{}), configured: make(chan struct{})},
	}
	client.onServerRequest = func(ctx context.Context, req *lsproto.RequestMessage) *lsproto.ResponseMessage {
		return onServerRequest(ctx, req)
	}
	var routing error
	go func() {
		defer close(client.external.dead)
		routing = client.MessageRouter(ctx)
	}()

	closed := false
	end := func() error {
		if closed {
			return nil
		}
		closed = true
		cancel()
		_ = toServer.Close()
		kill := time.AfterFunc(10*time.Second, func() { _ = process.Process.Kill() })
		<-client.external.dead
		_ = process.Wait()
		kill.Stop()
		if stderr.Len() > 0 {
			Record(t, "stderr", strings.ToValidUTF8(stderr.String(), "�"))
		}
		if routing != nil && !errors.Is(routing, context.Canceled) && !errors.Is(routing, io.ErrClosedPipe) {
			return routing
		}
		return nil
	}
	// A test that stops early never calls the function it gets.
	t.Cleanup(func() { _ = end() })
	return client, end
}

// died is closed when an external server is gone. For the reference's own server it never is.
func (c *LSPClient) died() <-chan struct{} {
	if c.external == nil {
		return nil
	}
	return c.external.dead
}

func (c *LSPClient) tooLate() <-chan time.Time {
	if c.external == nil {
		return nil
	}
	return time.After(limit)
}

func (c *LSPClient) noteRequest(t *testing.T, id *jsonrpc.ID, method lsproto.Method) {
	Record(t, "request", string(method))
	if c.external != nil {
		c.external.methods.Store(*id, string(method))
	}
}

// noteAnswer records a request that the server doesn't know.
func (c *LSPClient) noteAnswer(t *testing.T, id *jsonrpc.ID, resp *lsproto.ResponseMessage) {
	if c.external == nil || resp.Error == nil {
		return
	}
	method, _ := c.external.methods.Load(*id)
	if resp.Error.Code == int32(lsproto.ErrorCodeInvalidRequest) || resp.Error.Code == int32(lsproto.ErrorCodeMethodNotFound) {
		Record(t, "refused", fmt.Sprint(method))
	}
}

func (c *LSPClient) noteServerRequestAnswered(method lsproto.Method) {
	if c.external != nil && method == lsproto.MethodWorkspaceConfiguration {
		c.external.configuredOnce.Do(func() { close(c.external.configured) })
	}
}

// WaitForInit returns when the server has the user's settings.
func (c *LSPClient) WaitForInit(t *testing.T) {
	if c.external == nil {
		<-c.Server.InitComplete()
		return
	}
	select {
	case <-c.external.configured:
	case <-c.external.dead:
		t.Fatal("the server ended before it asked for the settings")
	case <-time.After(limit):
		Record(t, "timeout", "initialized")
		t.Fatal("the server never asked for the settings")
	}
}
