(* Counts the pulses of a flow meter. Called once every 10 ms.
   - total counts how often pulse went from FALSE to TRUE. If pulse is already TRUE in the very first call, that isn't one.
   - While reset is TRUE, total is 0 and pulses aren't added to it. A pulse that was TRUE before reset went off isn't counted afterwards.
   - per_second is the number of rising edges in the last full second. A second is 100 calls: per_second changes in call 100, 200, 300
     and so on, and then has the edges of the 100 calls that end with this one. reset doesn't touch it. Before call 100 it is 0. *)
FUNCTION_BLOCK Pulses
VAR_INPUT
    pulse : BOOL;
    reset : BOOL;
END_VAR
VAR_OUTPUT
    total : DINT;
    per_second : INT;
END_VAR

END_FUNCTION_BLOCK
