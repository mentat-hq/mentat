import json
t=lambda name,**a:{"tool":{"name":name,"arguments":a}}
print(json.dumps({"model":"fake:1b","turns":[{"steps":[{"think":"look","ms":40},{"pause":2500},t("run_command",command="touch made.txt")]},
 {"steps":[t("write_file",path="new.py",content="x = 1\ny = 2\n")]},
 {"steps":[t("ask_user",question="Which color, red or blue?")]},
 {"steps":[{"say":"All done here.\n","ms":20}]}],"default":"OK default."}))
