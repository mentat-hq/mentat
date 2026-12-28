kind: fixed

Long runs keep the end of a command, and Stop holds
- mentat sees the last lines of a long command again, where the test result usually is.
- Stop also holds at the moment a stuck worker is being replaced.
- A run goes on when the model's engine restarts while a long chat is being shortened.
