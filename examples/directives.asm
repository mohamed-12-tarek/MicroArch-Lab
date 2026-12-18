# owner: M5
# expected: 8 cycles, 0 stalls, 1 forward | R1=10 R2=20 R3=30 | memory {"0": 10, "4": 20}
.data
first:  .word 10
second: .word 20

.text
LW  R1, first(R0)     # 10
LW  R2, second(R0)    # 20
NOP
ADD R3, R1, R2        # 30
