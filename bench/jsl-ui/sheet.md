# Writing JMP scripts (JSL) with windows

Nothing here can run JSL: check the script by reading it. Use only boxes and messages you know exist.

- Start with `Names Default To Here( 1 );`. Names ignore capitals and spaces, so give a variable another name than a column. Columns: `dt:Weight`.
- `;` between statements, `,` between arguments. `If( test, a; b, test 2, c, d )`: no `else`. `For( i = 1, i <= N Items( x ), i++, ... )`.
  Join text with `||`, numbers through `Char( n )`. Lists and matrices count from 1: `N Items( list )`, `N Rows( matrix )`.

## Windows
- `New Window( "Title", V List Box( ... ) )`, inside it `H List Box`, `Line Up Box( N Col( 2 ), ... )`, `Panel Box( "title", ... )`. Name a box where
  it is made: `size = Number Edit Box( 5 )`.
- The script doesn't wait for a normal window. Read the boxes in the button's script, not after the window. With `<<Modal, <<Return Result` it waits:
  `win["Button"] == 1` is OK, `win["size"]` the value.
- `Button Box( "Go", first; second )`: one argument, run at each press.
- `Number Edit Box`: `<< Get`. `Text Edit Box`: `<< Get Text`. `Text Box`: `<< Set Text( "a" )`. `Combo Box( choices )` and `Radio Box`: `<< Get` is the
  number, so the text is `choices[box << Get]`. `List Box`: `<< Get Selected` is a list. `Check Box`: `<< Get( i )`.
- Swap content: `holder << Append( new box )`, `old box << Delete`.

## Tables and graphs
- `dt = Open( "file.csv" )`, `Column( dt, name )`. Different values: `Associative Array( dt:Name ) << Get Keys`.
- `dt << Select Where( dt:Weight > w & dt:Sex == s )` selects, `dt << Get Rows Where( ... )` gives row numbers, `dt << Get Selected Rows`,
  `dt << Clear Select`. A test on an empty cell is never true. Leave such cells out of totals with `!Is Missing( ... )`.
- Selected rows to a file: `part = dt << Subset( Selected Rows( 1 ), All Columns( 1 ) ); part << Save( "part.csv" ); Close( part, No Save )`.
- Graphs of one open table are linked by themselves. Don't copy the table, don't close it.
- One filter for two graphs: `Data Filter Context Box( H List Box( dt << Data Filter( Local ), Platform( dt, graph 1 ), Platform( dt, graph 2 ) ) )`.
- `Graph Builder( Variables( X( :Age ), Y( :Weight ) ), Elements( Points( X, Y ) ) )`.

## Databases, several scripts
- `dt = Open Database( "DSN=NAME;", "SELECT ...", "title" )`. No password in a script. JMP copies the connection text into the table unless
  `Pref( ODBC Hide Connection String( 1 ) )` ran first.
- Another script: `Include( "other.jsl", <<New Context )`, looked up in the default directory.
