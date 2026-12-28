(* Turns the raw number of an analog input card into a physical value.
   - raw 0 is at_zero, raw 27648 is at_full, in between it is a straight line. at_full may also be smaller than at_zero.
   - value never leaves the range between at_zero and at_full: a raw number below 0 or above 27648 gives the end of the range.
   - broken_wire is TRUE while raw is below -4864. value then keeps the last value it had before (0 if there was none).
   - overflow is TRUE while raw is above 32511. *)
FUNCTION_BLOCK Analog
VAR_INPUT
    raw : INT;
    at_zero : REAL;
    at_full : REAL;
END_VAR
VAR_OUTPUT
    value : REAL;
    broken_wire : BOOL;
    overflow : BOOL;
END_VAR

END_FUNCTION_BLOCK
