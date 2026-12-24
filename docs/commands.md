# Commands

```
mentat [--dir PATH] [--model NAME] [--plan] [--sysops] [--auto-edit] [--once] [TASK]   chat in this folder
mentat -c ["MESSAGE"]     open the folder's last chat, and send it a message
mentat -r [NAME ["MESSAGE"]]   pick an older chat from a list, or open the one with NAME in its title
mentat setup [--tier auto|cpu|small|medium|large] [--vision] [--model NAME] [--dry-run] [--yes]
                 [--fresh] [--keep-copilot] [--update-vscode] [--skip-vscode]
mentat update [--ext-only] update CLI + reinstall bundled VS Code extension
mentat models              tiers, what fits, what's downloaded
mentat demo [--reset|--check]   open a small shop with three bugs to try the agent on; --check: which are fixed
mentat demo --test [--model NAME]   mentat fixes a fresh copy alone, then the check (exit 0 = all fixed)
mentat use MODEL           download a model and switch mentat to it
mentat doctor [--speed]    check everything
mentat offline on|off|status   download no models and no engine
mentat uninstall [--models|--ollama]   remove llama.cpp and mentat's settings; --ollama: only Ollama and its models
mentat engine [status|start|stop|install|models|get|unload|remove] [NAME]   the model server; unload --force: also mid-reply
```

This is not every option: `mentat --help` and `mentat COMMAND -h` print the current list.

llama.cpp's server is the only model server, see [the plan](plans/llama-server.md). It answers this computer only. mentat
doesn't support pointing a laptop at a remote one: the agent, files and chats would be on the wrong machine. To work on
another computer, connect to it with SSH and run `mentat` there.
