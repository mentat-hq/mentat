#!/bin/sh
# Stand-in for python3 in real-vscode recipes with "modelEnsureStub" (#437): answers `-m mentat models ensure`
# from MENTAT_STUB_ENSURE (ask | missing | fresh) and never downloads; every other call runs the real python3.
# fresh: the --check call runs the REAL CLI (tier, reviewer=auto, the extension's flags) with Ollama and the GPU
# faked as the person's second machine (16 GB A4000, only the default model and qwen3.5:9b; CI runners have no GPU); the install call still fakes the progress.
if [ "$1 $2 $3 $4" = "-m mentat models ensure" ]; then
  case " $* " in
    *" --check "*)
      if [ "$MENTAT_STUB_ENSURE" = fresh ]; then
        shift 2
        exec python3 -c "import sys, mentat.ollama as o; o.local_models = lambda: ['qwen3.8:27b-q3', 'qwen3.5:9b']; o.running = lambda: True; import mentat.cli as c; from mentat.system import Machine; c.detect = lambda: Machine('linux', 'NVIDIA RTX A4000', 16.0, 32); main = c.main; sys.exit(main(sys.argv[1:]))" "$@"
      elif [ "$MENTAT_STUB_ENSURE" = ask ]; then echo '{"missing": [], "ask": ["llama3.1:405b"]}'
      else echo '{"missing": ["nemotron-3-nano:4b"], "ask": []}'; fi ;;
    *)
      echo "Default model 1 of 1: nemotron-3-nano:4b"
      for p in 5 20 40 60 80 100; do sleep 4; echo "pulling ${p}%"; done ;;
  esac
  exit 0
fi
exec python3 "$@"
