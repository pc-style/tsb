// Tells tsb-test which baselines a test compares. build.sh adds this file to tsc/internal/testutil/baseline.
package baseline

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

// localFolder is where the texts go that differ from their baseline.
func localFolder(testData string) string {
	if folder := os.Getenv("EDITOR_TEST_OUT"); folder != "" {
		return filepath.Join(folder, "local")
	}
	return filepath.Join(testData, "baselines", "local")
}

func referenceFolder(testData string) string {
	if folder := os.Getenv("EDITOR_TEST_DATA"); folder != "" {
		return filepath.Join(folder, "baselines", "reference")
	}
	return filepath.Join(testData, "baselines", "reference")
}

func noteBaseline(t *testing.T, name string) {
	folder := os.Getenv("EDITOR_TEST_OUT")
	if folder == "" {
		return
	}
	line, err := json.Marshal(map[string]string{"test": t.Name(), "kind": "baseline", "text": filepath.ToSlash(name)})
	if err != nil {
		t.Fatal(err)
	}
	f, err := os.OpenFile(filepath.Join(folder, "events.jsonl"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	if _, err := f.Write(append(line, '\n')); err != nil {
		t.Fatal(err)
	}
}
