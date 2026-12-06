package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"time"
)

const fixture = `{"id":"demo-clock-04","type":"clock","slot":4}
{"id":"demo-cap-04-20","type":"cap","from":4,"to":20,"kw":110}
{"id":"demo-cap-04-20","type":"cap","from":4,"to":20,"kw":110}`

func replay(in io.Reader, out io.Writer, target string, client *http.Client) error {
	sc := bufio.NewScanner(in)
	sc.Buffer(make([]byte, 2048), 16384)
	for i := 1; sc.Scan(); i++ {
		line := bytes.TrimSpace(sc.Bytes())
		if len(line) == 0 {
			continue
		}
		if !json.Valid(line) {
			return fmt.Errorf("line %d: invalid JSON", i)
		}
		res, err := client.Post(target, "application/json", bytes.NewReader(line))
		if err != nil {
			return fmt.Errorf("line %d: %w", i, err)
		}
		data, err := io.ReadAll(io.LimitReader(res.Body, 16384))
		res.Body.Close()
		if err != nil {
			return fmt.Errorf("line %d: %w", i, err)
		}
		if res.StatusCode != 200 {
			return fmt.Errorf("line %d: HTTP %d %s", i, res.StatusCode, bytes.TrimSpace(data))
		}
		if _, err = fmt.Fprintf(out, "%s\n", bytes.TrimSpace(data)); err != nil {
			return err
		}
	}
	return sc.Err()
}

func main() {
	port := flag.Int("port", 8765, "local simulator port")
	stdin := flag.Bool("stdin", false, "read NDJSON events from standard input")
	flag.Parse()
	if *port < 1 || *port > 65535 {
		fmt.Fprintln(os.Stderr, "invalid port")
		os.Exit(2)
	}
	var input io.Reader = bytes.NewBufferString(fixture)
	if *stdin {
		input = os.Stdin
	}
	client := &http.Client{Timeout: 7 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	if err := replay(input, os.Stdout, fmt.Sprintf("http://127.0.0.1:%d/api/events", *port), client); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
