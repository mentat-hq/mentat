#!/bin/sh
# Stand-in for python3 in real-vscode recipes with "modelEnsureStub" (#437): answers `-m mentat models ensure`
# from MENTAT_STUB_ENSURE (ask | missing) and never downloads; every other call runs the real python3.
if [ "$1 $2 $3 $4" = "-m mentat models ensure" ]; then
  case " $* " in
    *" --check "*)
      if [ "$MENTAT_STUB_ENSURE" = ask ]; then echo '{"missing": [], "ask": ["llama3.1:405b"]}'
      else echo '{"missing": ["nemotron-3-nano:4b"], "ask": []}'; fi ;;
    *)
      echo "Default model 1 of 1: nemotron-3-nano:4b"
      for p in 5 20 40 60 80 100; do sleep 4; echo "pulling ${p}%"; done ;;
  esac
  exit 0
fi
exec python3 "$@"
