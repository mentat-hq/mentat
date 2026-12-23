# Commands

```
mentat [--dir PATH] [--model NAME] [--plan] [--sysops] [--auto-edit] [--once] [TASK]   chat in this folder
mentat setup [--tier auto|cpu|small|medium|large] [--vision] [--model NAME] [--models-from SOURCE] [--dry-run] [--yes]
                 [--fresh] [--keep-copilot] [--update-vscode] [--skip-vscode]
mentat update [--ext-only] update CLI + reinstall bundled VS Code extension
mentat models              tiers, what fits, what's downloaded
mentat sources [on|off SOURCE]   show or toggle model download sources
mentat demo [--reset|--check]   open a small shop with three bugs to try the agent on; --check: which are fixed
mentat demo --test [--model NAME]   mentat fixes a fresh copy alone, then the check (exit 0 = all fixed)
mentat use MODEL           download any Ollama model and switch mentat to it
mentat doctor [--speed]    check everything
mentat offline on|off|status   download no models and no engine
mentat uninstall [--models|--ollama]   remove mentat's settings; --ollama: only Ollama and its models
mentat engine [status|start|stop|use|install|models|get|unload|remove] [NAME]   the model server
```

This is not every option: `mentat --help` and `mentat COMMAND -h` print the current list.

Ollama is the default model server. llama.cpp's server is opt-in while it is being built in
(`mentat engine use llamacpp`, back with `mentat engine use ollama`); see [the plan](plans/llama-server.md).

`mentat doctor` reports a problem when other machines can reach Ollama. mentat doesn't support pointing a laptop
at a remote Ollama: its API has no login, and the agent, files and chats would be on the wrong machine. To work on
another computer, connect to it with SSH and run `mentat` there.
