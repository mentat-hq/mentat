kind: fixed

mentat starts only as many tests at once as a container allows
In a container with a limit it counted every processor of the machine, and tests could fail for lack of time.
