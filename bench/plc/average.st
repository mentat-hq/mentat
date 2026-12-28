(* Average of the newest samples.
   - In a call with take TRUE, sample is added. With take FALSE nothing changes. take may stay TRUE: then every call adds one.
   - mean is the average of the newest size samples, or of all there are while there are fewer. used says how many that are.
     Without a sample both are 0.
   - size below 1 counts as 1, above 20 as 20. When the size that counts changes, all samples are forgotten, before a sample of the same call is added.
   - Samples may be as large as an INT can be. *)
FUNCTION_BLOCK Average
VAR_INPUT
    sample : INT;
    take : BOOL;
    size : INT;
END_VAR
VAR_OUTPUT
    mean : REAL;
    used : INT;
END_VAR

END_FUNCTION_BLOCK
