# owner: M5
# expected: 9 cycles, 1 stall, 2 forwards | R1=40 R2=40 R3=40 | memory {"0": 40}
ADDI R1, R0, 40
SW   R1, 0(R0)
LW   R2, 0(R0)
ADD  R3, R2, R0     # reads the LW result directly -> one Load-Use stall
