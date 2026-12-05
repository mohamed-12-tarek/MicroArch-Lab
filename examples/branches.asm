# owner: M5
# expected: 30 cycles, 0 stalls, 7 forwards | R2=15 R3=15
# A counted loop: a taken branch flushes IF/ID, costing 2 cycles per iteration.
ADDI R1, R0, 5       # counter
ADDI R2, R0, 0       # sum
loop:
ADD  R2, R2, R1
ADDI R1, R1, -1      # decrement the counter
BNE  R1, R0, loop    # repeat while the counter is not zero
ADDI R3, R2, 0       # copy the result (R3 = 15)
