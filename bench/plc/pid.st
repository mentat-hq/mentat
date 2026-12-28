(* One step of a PID controller. Called once every 10 ms, so dt is 0.01 seconds.
   - Automatic (manual FALSE): e = setpoint - actual, d = kd * (last actual - actual) / dt, with the actual of the call before
     (d is 0 in the very first call), new_i = i + ki * e * dt, out = kp * e + new_i + d.
   - out is limited to 0.0 to 100.0. In a call where the limit cuts it, i keeps its old value. Otherwise i becomes new_i. i starts at 0.
   - limited is TRUE in a call where the limit cuts out.
   - Manual (manual TRUE): out = manual_out, limited to 0.0 to 100.0, limited is FALSE, and i becomes out - kp * e, so that out doesn't
     jump when it goes back to automatic. *)
FUNCTION_BLOCK PidStep
VAR_INPUT
    setpoint : REAL;
    actual : REAL;
    kp : REAL;
    ki : REAL;
    kd : REAL;
    manual : BOOL;
    manual_out : REAL;
END_VAR
VAR_OUTPUT
    out : REAL;
    limited : BOOL;
END_VAR

END_FUNCTION_BLOCK
