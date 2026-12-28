(* Debounces a push button. Called once every 10 ms.
   - clean takes over the value of raw once raw has had that new value for the time hold without a break, both ways (on and off).
   - Any shorter change of raw is ignored, and the time starts again with the next change.
   - clean is FALSE at the start. presses counts how often clean went from FALSE to TRUE, in the same call. *)
FUNCTION_BLOCK Debounce
VAR_INPUT
    raw : BOOL;
    hold : TIME;
END_VAR
VAR_OUTPUT
    clean : BOOL;
    presses : DINT;
END_VAR

END_FUNCTION_BLOCK
