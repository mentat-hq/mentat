(* Fills a tank with one pump. Called once every 10 ms.
   - The pump goes on when level is at or below low, off when level is at or above high, and in between it stays as it is.
   - With sensor_ok FALSE the pump is off. Once the sensor is back, the pump stays off until level is at or below low again.
   - If low isn't smaller than high, bad_limits is TRUE, otherwise FALSE. With bad limits the pump is off, and it stays off
     afterwards until level is at or below low again.
   - starts counts how often the pump went on. Everything counts from the same call on. *)
FUNCTION_BLOCK Tank
VAR_INPUT
    level : REAL;
    low : REAL;
    high : REAL;
    sensor_ok : BOOL;
END_VAR
VAR_OUTPUT
    pump : BOOL;
    bad_limits : BOOL;
    starts : DINT;
END_VAR

END_FUNCTION_BLOCK
