// The reference's language server on files in memory, called as tsb-test is: `--editor FILE`. It proves the harness: the editor tests
// must pass with it as they do with the server inside them.
//
// With `--mapper NAME` it is one of the content mappers of the tests instead, on standard input and output, for tsb to start.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"testing"

	"github.com/microsoft/TypeScript/tsc/internal/bundled"
	"github.com/microsoft/TypeScript/tsc/internal/core"
	"github.com/microsoft/TypeScript/tsc/internal/lsp"
	"github.com/microsoft/TypeScript/tsc/internal/testutil/contentmappertest"
	"github.com/microsoft/TypeScript/tsc/internal/testutil/harnessutil"
	"github.com/microsoft/TypeScript/tsc/internal/testutil/lsptestutil"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
	"github.com/microsoft/TypeScript/tsc/internal/vfs/vfstest"
)

func runMapper(name string) error {
	mapper, err := contentmappertest.NewSpawner().Spawn([]string{name}, "", io.Discard)
	if err != nil {
		return err
	}
	go func() {
		_, _ = io.Copy(mapper, os.Stdin)
		_ = mapper.Close()
	}()
	_, err = io.Copy(os.Stdout, mapper)
	return err
}

func main() {
	if len(os.Args) == 3 && os.Args[1] == "--mapper" {
		if err := runMapper(os.Args[2]); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	if len(os.Args) != 3 || os.Args[1] != "--editor" {
		fmt.Fprintln(os.Stderr, "usage: editor-reference --editor SCENE | --mapper NAME")
		os.Exit(2)
	}
	var scene lsptestutil.Scene
	if err := json.Unmarshal(core.Must(os.ReadFile(os.Args[2])), &scene); err != nil {
		panic(err)
	}
	files := map[string]any{}
	for _, f := range scene.Files {
		if f.Target != "" {
			files[f.Name] = vfstest.Symlink(f.Target)
		} else {
			files[f.Name] = f.Text
		}
	}
	settings := map[string]string{}
	for _, s := range scene.Settings {
		settings[s.Name] = s.Value
	}
	root := tspath.RootedDirectoryPathFromNormalized("/")
	// As newFourslash has them.
	options := &core.CompilerOptions{SkipDefaultLibCheck: core.TSTrue, Target: core.ScriptTargetLatestStandard, Jsx: core.JsxEmitPreserve}
	harness := harnessutil.HarnessOptions{CaseSensitivity: tspath.CaseSensitive, CurrentDirectory: root}
	harnessutil.SetOptionsFromTestConfig(&testing.T{}, settings, options, &harness, root, true)
	sensitivity := tspath.CaseInsensitive
	if scene.CaseSensitive {
		sensitivity = tspath.CaseSensitive
	}
	server := lsp.NewServer(&lsp.ServerOptions{
		In: lsp.ToReader(os.Stdin), Out: lsp.ToWriter(os.Stdout), Err: io.Discard,
		Cwd: root, FS: bundled.WrapFS(vfstest.FromMap(files, sensitivity)), DefaultLibraryPath: bundled.LibPath(),
		Spawn: contentmappertest.NewSpawner().Spawn,
	})
	server.SetCompilerOptionsForInferredProjects(context.Background(), options)
	if err := server.Run(context.Background()); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
