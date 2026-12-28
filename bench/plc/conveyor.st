(* Runs a conveyor. Called once every 10 ms. state is 0 idle, 1 starting, 2 running, 3 fault. The outputs always fit the state of the same call.
   - Idle: a rising edge of start goes to starting, if stop is FALSE and safe is TRUE.
   - Starting: horn is TRUE for 2 seconds, the motor is still off. Then running.
   - Running: motor is TRUE. If the light barrier at the end (blocked) is TRUE for 3 seconds without a break, it goes to fault.
   - Starting and running: stop TRUE goes to idle.
   - Fault: motor and horn are off, lamp is TRUE. A rising edge of reset goes to idle. start and stop do nothing.
   - safe FALSE goes to idle from starting and running at once. It doesn't clear a fault.
   - A start button that is held doesn't start it again: that takes a new rising edge, also after a fault. *)
FUNCTION_BLOCK Conveyor
VAR_INPUT
    start : BOOL;
    stop : BOOL;
    safe : BOOL;
    blocked : BOOL;
    reset : BOOL;
END_VAR
VAR_OUTPUT
    state : INT;
    motor : BOOL;
    horn : BOOL;
    lamp : BOOL;
END_VAR

END_FUNCTION_BLOCK
