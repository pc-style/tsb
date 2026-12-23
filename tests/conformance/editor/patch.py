"""Writes changed copies of a few files of the reference's test harness, and the overlay that makes `go build` use them.

usage: patch.py REFERENCE OUT      (called by build.sh; the reference checkout stays as it is)

The copies differ only in where the language server runs, in where baselines are read and written, and in what is noted for tsb-test.
Each change names the text it replaces, so a reference that has moved on fails here and not in a test."""
import json
import sys
from pathlib import Path

reference, out = Path(sys.argv[1]), Path(sys.argv[2])
here = Path(__file__).resolve().parent
overlay = {}


def patch(name, *changes):
    text = (reference / name).read_text()
    for old, new in changes:
        if text.count(old) != 1:
            sys.exit(f"{name}: expected this text once, found it {text.count(old)} times:\n{old}")
        text = text.replace(old, new)
    copy = out / name.replace("/", "_")
    copy.write_text(text)
    overlay[str(reference / name)] = str(copy)


patch(
    "internal/testutil/lsptestutil/lspclient.go",
    ("\tServer       *lsp.Server\n", "\tServer       *lsp.Server\n\texternal     *external\n"),
    ("\tresponseChan := make(chan *lsproto.ResponseMessage, 1)\n",
     "\tc.noteRequest(t, reqID, req.Method)\n\tresponseChan := make(chan *lsproto.ResponseMessage, 1)\n"),
    ("\tcase resp = <-responseChan:\n\t\tif resp == nil {\n\t\t\treturn nil, false\n\t\t}\n",
     "\tcase resp = <-responseChan:\n\t\tif resp == nil {\n\t\t\treturn nil, false\n\t\t}\n\t\tc.noteAnswer(t, reqID, resp)\n"
     "\tcase <-c.died():\n\t\tRecord(t, \"died\", \"\")\n\t\tt.Fatal(\"the server ended without an answer\")\n"
     "\tcase <-c.tooLate():\n\t\tRecord(t, \"timeout\", \"\")\n\t\tt.Fatalf(\"no answer within %v\", limit)\n"),
    ("\t\treturn fmt.Errorf(\"failed to write server request response: %w\", err)\n\t}\n",
     "\t\treturn fmt.Errorf(\"failed to write server request response: %w\", err)\n\t}\n\tc.noteServerRequestAnswered(req.Method)\n"),
    ("\tc.Server.SetCompilerOptionsForInferredProjects(c.ctx, options)\n",
     "\tif c.Server != nil {\n\t\tc.Server.SetCompilerOptionsForInferredProjects(c.ctx, options)\n\t}\n"),
)
patch(
    "internal/fourslash/fourslash.go",
    ("\tclient, closeClient := lsptestutil.NewLSPClient(t, serverOpts, f.handleServerRequest)\n",
     "\tif lsptestutil.IsExternal() && testData.isStateBaseliningEnabled() {\n"
     "\t\tlsptestutil.Unsupported(t, \"the baseline lists the reference server's own projects, which no request asks for\")\n\t}\n"
     "\tif lsptestutil.IsExternal() && options.ContentMapperSpawner != nil {\n"
     "\t\tlsptestutil.Unsupported(t, \"content mappers that run inside the test\")\n\t}\n"
     "\tclient, closeClient := lsptestutil.NewClientFor(\n"
     "\t\tt, serverOpts, f.handleServerRequest, testfs, testData.GlobalOptions, harnessOptions.CaseSensitivity == tspath.CaseSensitive,\n\t)\n"),
    ("\t<-f.client.Server.InitComplete()\n", "\tf.client.WaitForInit(t)\n"),
)
patch(
    "internal/testutil/baseline/baseline.go",
    ("\trecordBaseline(t, filepath.Join(subfolder, fileName))\n",
     "\trecordBaseline(t, filepath.Join(subfolder, fileName))\n\tnoteBaseline(t, filepath.Join(subfolder, fileName))\n"),
    ("\tlocalRoot     = filepath.Join(repo.TestDataPath(), \"baselines\", \"local\")\n"
     "\treferenceRoot = filepath.Join(repo.TestDataPath(), \"baselines\", \"reference\")\n",
     "\tlocalRoot     = localFolder(repo.TestDataPath())\n\treferenceRoot = referenceFolder(repo.TestDataPath())\n"),
)
overlay[str(reference / "internal/testutil/baseline/external.go")] = str(here / "baselines.go")
overlay[str(reference / "internal/testutil/lsptestutil/external.go")] = str(here / "external.go")
overlay[str(reference / "cmd/editor_reference/main.go")] = str(here / "reference/main.go")
(out / "overlay.json").write_text(json.dumps({"Replace": overlay}))
