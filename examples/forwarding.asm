# owner: M5
# expected: 8 cycles, 0 stalls, 3 forwards | R1=1 R2=2 R3=4 R4=8
ADDI R1, R0, 1
ADD  R2, R1, R1
ADD  R3, R2, R2
ADD  R4, R3, R3
