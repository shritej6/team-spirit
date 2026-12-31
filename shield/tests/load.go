// Load client for the shield tests. It uses Go's own TLS library, so it does
// not share code with the server or with the shield.
//
// It opens OLD connections and prints "ready". Until its input closes it keeps
// using them and opens new ones of every kind. It never reconnects quietly: a
// lost connection or a wrong byte is an error. Then it prints one JSON line.
package main

import (
	"bufio"
	"crypto/sha256"
	"crypto/tls"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"sync"
	"sync/atomic"
	"time"
)

type kind struct {
	name   string
	config *tls.Config
}

type result struct {
	OldConnections int              `json:"old_connections"`
	OldAnswers     int64            `json:"old_answers"`
	OldAnswersMin  int64            `json:"old_answers_min"`
	New            map[string]int64 `json:"new"`
	Errors         []string         `json:"errors"`
	ErrorCount     int              `json:"error_count"`
}

var (
	addr   = flag.String("addr", "127.0.0.1:8443", "server")
	old    = flag.Int("old", 50, "connections opened before the change")
	churn  = flag.Int("churn", 2, "goroutines that open new connections, per kind")
	hashes = map[string]string{}
	out    = result{New: map[string]int64{}, Errors: []string{}}
	lock   sync.Mutex
	stop   atomic.Bool
)

func failed(what string, err error) {
	lock.Lock()
	defer lock.Unlock()
	out.ErrorCount++
	if len(out.Errors) < 10 {
		out.Errors = append(out.Errors, fmt.Sprintf("%s: %v", what, err))
	}
}

func dial(c *tls.Config) (*tls.Conn, *bufio.Reader, error) {
	conn, err := tls.Dial("tcp", *addr, c)
	if err != nil {
		return nil, nil, err
	}
	conn.SetDeadline(time.Now().Add(10 * time.Minute))
	return conn, bufio.NewReader(conn), nil
}

// fetch sends one request and compares every byte with the file on disk.
func fetch(conn *tls.Conn, r *bufio.Reader, host string) error {
	fmt.Fprintf(conn, "GET /body HTTP/1.1\r\nHost: %s\r\n\r\n", host)
	answer, err := http.ReadResponse(r, nil)
	if err != nil {
		return err
	}
	defer answer.Body.Close()
	h := sha256.New()
	if _, err := io.Copy(h, answer.Body); err != nil {
		return err
	}
	if got := hex.EncodeToString(h.Sum(nil)); got != hashes[host] {
		return fmt.Errorf("wrong bytes, status %d", answer.StatusCode)
	}
	return nil
}

func useOld(conn *tls.Conn, r *bufio.Reader, ready, done *sync.WaitGroup) {
	defer done.Done()
	defer conn.Close()
	err := fetch(conn, r, "a.test")
	ready.Done()
	n := int64(1)
	for ; err == nil && !stop.Load(); n++ {
		time.Sleep(time.Millisecond)
		err = fetch(conn, r, "a.test")
	}
	if err != nil {
		failed("old connection", err)
	}
	lock.Lock()
	defer lock.Unlock()
	out.OldAnswers += n
	if out.OldAnswersMin == 0 || n < out.OldAnswersMin {
		out.OldAnswersMin = n
	}
}

func openNew(k kind, done *sync.WaitGroup) {
	defer done.Done()
	for !stop.Load() {
		conn, r, err := dial(k.config)
		if err == nil {
			err = fetch(conn, r, k.config.ServerName)
		}
		if err != nil {
			failed(k.name, err)
			continue
		}
		s := conn.ConnectionState()
		conn.Close()
		lock.Lock()
		out.New[k.name+" "+s.CurveID.String()]++
		lock.Unlock()
	}
}

func kinds() []kind {
	// Named here because Go's own defaults differ between its versions.
	classic := []tls.CurveID{tls.X25519, tls.CurveP256}
	modern := []tls.CurveID{tls.X25519MLKEM768, tls.X25519, tls.CurveP256}
	all := []kind{
		{"modern", &tls.Config{ServerName: "a.test", CurvePreferences: modern}},
		{"modern-second-name", &tls.Config{ServerName: "b.test", CurvePreferences: modern}},
		{"classic", &tls.Config{ServerName: "a.test", CurvePreferences: classic}},
		{"p384-second-name", &tls.Config{ServerName: "b.test", CurvePreferences: []tls.CurveID{tls.CurveP384}}},
		{"tls12", &tls.Config{ServerName: "a.test", MaxVersion: tls.VersionTLS12, CurvePreferences: classic}},
	}
	for i := range all {
		all[i].config.InsecureSkipVerify = true // test certificates
	}
	return all
}

func main() {
	flag.Parse()
	for _, host := range []string{"a.test", "b.test"} {
		body, err := os.ReadFile(flag.Arg(0) + "/" + host + "/body")
		if err != nil {
			panic(err)
		}
		sum := sha256.Sum256(body)
		hashes[host] = hex.EncodeToString(sum[:])
	}
	var ready, done sync.WaitGroup
	for i := 0; i < *old; i++ {
		conn, r, err := dial(&tls.Config{ServerName: "a.test", InsecureSkipVerify: true})
		if err != nil {
			panic(err)
		}
		out.OldConnections++
		ready.Add(1)
		done.Add(1)
		go useOld(conn, r, &ready, &done)
	}
	ready.Wait()
	for _, k := range kinds() {
		for i := 0; i < *churn; i++ {
			done.Add(1)
			go openNew(k, &done)
		}
	}
	fmt.Println("ready")
	io.Copy(io.Discard, os.Stdin)
	stop.Store(true)
	done.Wait()
	json.NewEncoder(os.Stdout).Encode(out)
}
