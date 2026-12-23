// Prints what the reference's checker answers about the symbols of each case that corpus.py wrote: symoracle LIST OUT.
package main

import (
	"bufio"
	"context"
	"fmt"
	"os"
	"strings"

	"github.com/microsoft/TypeScript/tsc/internal/bundled"
	"github.com/microsoft/TypeScript/tsc/internal/checker"
	"github.com/microsoft/TypeScript/tsc/internal/compiler"
	"github.com/microsoft/TypeScript/tsc/internal/tsoptions"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
	"github.com/microsoft/TypeScript/tsc/internal/vfs/osvfs"
)

func main() {
	data, _ := os.ReadFile(os.Args[1])
	out, _ := os.Create(os.Args[2])
	w := bufio.NewWriter(out)
	for _, l := range strings.Split(strings.TrimSpace(string(data)), "\n") {
		p := strings.Split(l, "\t")
		run(p[0], p[1], strings.Split(p[2], "\x1f"), w)
	}
	w.Flush()
	out.Close()
}

func run(root, title string, args []string, w *bufio.Writer) {
	fmt.Fprintf(w, "F %s\n", title)
	defer func() {
		if r := recover(); r != nil {
			fmt.Fprintf(w, "PANIC %v\n", r)
		}
		fmt.Fprintf(w, "E\n")
	}()
	fs := bundled.WrapFS(osvfs.FS())
	cmd := tsoptions.ParseCommandLine(args, fs, tspath.RootedDirectoryPath(root))
	host := compiler.NewCompilerHost(fs, bundled.LibPath(), nil, nil, nil)
	program, err := compiler.NewProgram(context.Background(), compiler.ProgramOptions{ProgramConfig: compiler.ProgramConfig{Config: cmd}, ProgramHosts: compiler.ProgramHosts{Host: host}})
	if err != nil {
		panic(err)
	}
	c, done := program.GetTypeChecker(context.Background())
	defer done()
	checker.SymDump(c, root, w)
}
