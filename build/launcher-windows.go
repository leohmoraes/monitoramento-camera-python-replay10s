package main

import (
	"fmt"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
)

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		fmt.Fprintln(os.Stderr, "Pressione Enter para fechar.")
		fmt.Scanln()
		os.Exit(1)
	}
}

func run() error {
	executable, err := os.Executable()
	if err != nil {
		return err
	}
	base := filepath.Dir(executable)
	args := []string{filepath.Join(base, "gravador.py")}
	if len(os.Args) == 1 {
		args = append(args, "--config", filepath.Join(base, "gravador.json"))
	} else {
		args = append(args, os.Args[1:]...)
	}
	cmd := exec.Command(filepath.Join(base, "runtime", "python.exe"), args...)
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
	// O Python recebe Ctrl+C no mesmo console e encerra a captura.
	interrupt := make(chan os.Signal, 1)
	signal.Notify(interrupt, os.Interrupt)
	defer signal.Stop(interrupt)
	return cmd.Run()
}
