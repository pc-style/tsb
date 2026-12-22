// config_oracle runs the reference's command-line, tsconfig.json and file-matching code on cases described in JSON.
// tests/config/dump.blood takes the same cases and prints the same results; tests/config/compare.py sets them side by side.
//
//	config_oracle CASES     one JSON case per line in, one JSON result per line out
package main

import (
	"bufio"
	"fmt"
	"os"
	"strings"

	"github.com/microsoft/TypeScript/tsc/internal/ast"
	"github.com/microsoft/TypeScript/tsc/internal/collections"
	"github.com/microsoft/TypeScript/tsc/internal/core"
	"github.com/microsoft/TypeScript/tsc/internal/diagnosticwriter"
	"github.com/microsoft/TypeScript/tsc/internal/json"
	"github.com/microsoft/TypeScript/tsc/internal/tsoptions"
	"github.com/microsoft/TypeScript/tsc/internal/tspath"
	"github.com/microsoft/TypeScript/tsc/internal/vfs"
	"github.com/microsoft/TypeScript/tsc/internal/vfs/vfsmatch"
	"github.com/microsoft/TypeScript/tsc/internal/vfs/vfstest"
)

type inFile struct {
	Name string `json:"name"`
	Text string `json:"text"`
	// Target makes the entry a link.
	Target string `json:"target"`
}

type inCase struct {
	// command, build, tsconfig, json or read_directory
	Kind          string   `json:"kind"`
	Cwd           string   `json:"cwd"`
	CaseSensitive bool     `json:"case_sensitive"`
	Files         []inFile `json:"files"`
	Args          []string `json:"args"`
	// The config file, for tsconfig and json.
	Config string `json:"config"`
	// For read_directory.
	Extensions []string `json:"extensions"`
	Includes   []string `json:"includes"`
	Excludes   []string `json:"excludes"`
	Depth      int      `json:"depth"`
}

func check(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func fileSystem(c *inCase) vfs.FS {
	sensitivity := tspath.CaseInsensitive
	if c.CaseSensitive {
		sensitivity = tspath.CaseSensitive
	}
	entries := map[string]any{}
	for _, f := range c.Files {
		if f.Target != "" {
			entries[f.Name] = vfstest.Symlink(f.Target)
		} else {
			entries[f.Name] = f.Text
		}
	}
	return vfstest.FromMap(entries, sensitivity)
}

func errorsText(errors []*ast.Diagnostic) string {
	var b strings.Builder
	diagnosticwriter.WriteFormatDiagnostics(&b, diagnosticwriter.FromASTDiagnostics(errors), &diagnosticwriter.FormattingOptions{NewLine: "\n"})
	return b.String()
}

func fileNames(names []tspath.RootedFilePath) []string {
	return core.Map(names, tspath.RootedFilePath.AsString)
}

func dumpConfig(c *inCase, fs vfs.FS, cwd tspath.RootedDirectoryPath) map[string]any {
	line := tsoptions.ParseCommandLine(c.Args, fs, cwd)
	raw := &collections.OrderedMap[string, any]{}
	raw.Set("compilerOptions", line.Raw)
	config := tspath.ToRootedFilePath(c.Config, cwd)
	parsed, errors := tsoptions.GetParsedCommandLineOfConfigFile(config, line.CompilerOptions(), raw, tsoptions.NewDefaultParseConfigHost(fs), nil)
	if parsed == nil {
		return map[string]any{"unreadable": errorsText(errors)}
	}
	wildcards := map[string]bool{}
	for dir, recursive := range parsed.WildcardDirectories() {
		wildcards[dir.AsString()] = recursive
	}
	return map[string]any{
		"options":             parsed.CompilerOptions(),
		"typeAcquisition":     parsed.TypeAcquisition(),
		"fileNames":           fileNames(parsed.FileNames()),
		"references":          parsed.ProjectReferences(),
		"wildcardDirectories": wildcards,
		"extended":            fileNames(parsed.ExtendedSourceFiles()),
		"compileOnSave":       parsed.CompileOnSave,
		"raw":                 parsed.Raw,
		"showConfig":          tsoptions.ConvertToTSConfig(parsed, config),
		"errors":              errorsText(parsed.GetConfigFileParsingDiagnostics()),
	}
}

func dump(c *inCase) (result map[string]any) {
	defer func() {
		if e := recover(); e != nil {
			result = map[string]any{"panic": fmt.Sprint(e)}
		}
	}()
	fs := fileSystem(c)
	cwd := tspath.RootedDirectoryPathFromAbsolute(c.Cwd)
	switch c.Kind {
	case "command":
		line := tsoptions.ParseCommandLine(c.Args, fs, cwd)
		return map[string]any{
			"raw":       line.Raw,
			"options":   line.CompilerOptions(),
			"fileNames": fileNames(line.FileNames()),
			"errors":    errorsText(line.Errors),
		}
	case "build":
		line := tsoptions.ParseBuildCommandLine(c.Args, fs, cwd)
		return map[string]any{
			"buildOptions":    line.BuildOptions,
			"compilerOptions": line.CompilerOptions,
			"projects":        line.Projects,
			"errors":          errorsText(line.Errors),
		}
	case "tsconfig":
		return dumpConfig(c, fs, cwd)
	case "read_directory":
		depth := c.Depth
		if depth == 0 {
			depth = vfsmatch.UnlimitedDepth
		}
		return map[string]any{"fileNames": fileNames(vfsmatch.ReadDirectory(fs, cwd, c.Extensions, c.Excludes, c.Includes, depth))}
	}
	panic("unknown kind " + c.Kind)
}

func main() {
	in, err := os.Open(os.Args[1])
	check(err)
	lines := bufio.NewScanner(in)
	lines.Buffer(nil, 1<<26)
	out := bufio.NewWriter(os.Stdout)
	for lines.Scan() {
		var c inCase
		check(json.Unmarshal(lines.Bytes(), &c))
		text, err := json.Marshal(dump(&c), json.Deterministic(true))
		check(err)
		out.Write(text)
		out.WriteByte('\n')
	}
	check(lines.Err())
	check(out.Flush())
}
