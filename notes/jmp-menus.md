kind: new
where: run-file

Turn a JMP script with a menu into saved analyses, in your terminal
`mentat convert MENU.jsl` makes one for each button, and `mentat run` lists them under the menu's title.
- It asks what the script doesn't say, such as which server is meant, and tells what it left out.
- A radio or combo box that decides what runs counts as a menu too.
- Running them works on Snowflake and on data files, not on SQL Server yet.
