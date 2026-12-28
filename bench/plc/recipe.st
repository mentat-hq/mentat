(* Runs the five steps of an oven recipe. Called once every 10 ms: every call counts as 10 ms.
   - A rising edge of start, while no recipe runs, takes over durations and temperatures and begins with step 1 in the same call. Changes of
     the two inputs during a recipe have no effect.
   - A step runs for as many calls as fit in its time, the first one included: with T#50ms it is the step in exactly 5 calls. The next step
     begins in the call after that. A step with T#0ms is left out. All times are multiples of 10 ms.
   - step is the running step, 1 to 5, or 0. temperature is that step's temperature, or 0.0.
   - done is TRUE in exactly one call, the one after the last step's last call. step is 0 again in that call. If all steps are left out, that is
     the call with the rising edge of start.
   - While pause is TRUE the step and temperature stay, and the call doesn't count for the step's time.
   - abort TRUE ends the recipe in the same call: step 0, temperature 0.0, no done. It wins over start and pause. *)
FUNCTION_BLOCK Recipe
VAR_INPUT
    start : BOOL;
    pause : BOOL;
    abort : BOOL;
    durations : ARRAY[1..5] OF TIME;
    temperatures : ARRAY[1..5] OF REAL;
END_VAR
VAR_OUTPUT
    step : INT;
    temperature : REAL;
    done : BOOL;
END_VAR

END_FUNCTION_BLOCK
