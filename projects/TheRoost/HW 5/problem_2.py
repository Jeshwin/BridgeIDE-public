sbox = {
    0b0000: 0b1001,
    0b0001: 0b0100,
    0b0010: 0b1010,
    0b0011: 0b1011,
    0b0100: 0b1101,
    0b0101: 0b0001,
    0b0110: 0b1000,
    0b0111: 0b0101,
    0b1000: 0b0110,
    0b1001: 0b0010,
    0b1010: 0b0000,
    0b1011: 0b0011,
    0b1100: 0b1100,
    0b1101: 0b1110,
    0b1110: 0b1111,
    0b1111: 0b0111
}

print("STATE")
print("-----")
print("|1|3|")
print("-----")
print("|2|4|")
print("-----")

state1 = int(input("Enter nibble 1: "), 2)
state2 = int(input("Enter nibble 2: "), 2)
state3 = int(input("Enter nibble 3: "), 2)
state4 = int(input("Enter nibble 4: "), 2)

# 1. Do Nibble Substitution
print("\nNIBBLE SUBSTITUTION")
print("-----------")
print(f"|{format(sbox[state1], '04b')}|{format(sbox[state3], '04b')}|")
print("-----------")
print(f"|{format(sbox[state2], '04b')}|{format(sbox[state4], '04b')}|")
print("-----------")

# 2. Do Reverse Nibble Substitution
sbox_inverse = {v: k for k, v in sbox.items()}
print("\nREVERSE NIBBLE SUBSTITUTION")
print("-----------")
print(
    f"|{format(sbox_inverse[state1], '04b')}|{format(sbox_inverse[state3], '04b')}|"
)
print("-----------")
print(
    f"|{format(sbox_inverse[state2], '04b')}|{format(sbox_inverse[state4], '04b')}|"
)
print("-----------")


def mix_columns(n1, n2):
    m1 = ((((n1 & 0b1000) >> 3) ^ ((n2 & 0b0010) >> 1)) << 3)
    m1 += ((((n1 & 0b0100) >> 2) ^ ((n2 & 0b1000) >> 3) ^ (n2 & 0b0001)) << 2)
    m1 += ((((n1 & 0b0010) >> 1) ^ ((n2 & 0b1000) >> 3) ^
            ((n2 & 0b0100) >> 2)) << 1)
    m1 += ((n1 & 0b0001)) ^ ((n2 & 0b0100) >> 2)

    m2 = ((((n1 & 0b0010) >> 1) ^ ((n2 & 0b1000) >> 3)) << 3)
    m2 += ((((n1 & 0b1000) >> 3) ^ ((n1 & 0b0001)) ^
            ((n2 & 0b0100) >> 2)) << 2)
    m2 += ((((n1 & 0b1000) >> 3) ^ ((n1 & 0b0100) >> 2) ^
            ((n2 & 0b0010) >> 1)) << 1)
    m2 += ((n1 & 0b0100) >> 2) ^ ((n2 & 0b0001))

    return [m1, m2]


# 3. Do Mix Columns
print("\nMIX COLUMNS")
print("-----------")
print(
    f"|{format(mix_columns(state1, state2)[0], '04b')}|{format(mix_columns(state3, state4)[0], '04b')}|"
)
print("-----------")
print(
    f"|{format(mix_columns(state1, state2)[1], '04b')}|{format(mix_columns(state3, state4)[1], '04b')}|"
)
print("-----------")
