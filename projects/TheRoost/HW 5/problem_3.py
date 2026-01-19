def key_expansion(key):
    W = [0] * 6
    W[0] = key & 0b0000000011111111
    W[1] = (key & 0b1111111100000000) >> 8

    def rotnib(byte):
        return ((byte & 0b00001111) << 4) ^ (byte >> 4)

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

    def subnib(byte):
        return sbox[byte >> 4] << 4 ^ sbox[byte & 0b1111]

    W[2] = W[0] ^ 0b10000000 ^ subnib(rotnib(W[1]))
    W[3] = W[1] ^ W[2]
    W[4] = W[2] ^ 0b01100000 ^ subnib(rotnib(W[3]))
    W[5] = W[3] ^ W[4]

    print(f"K_0: {format(W[0], '08b')}{format(W[1], '08b')}")
    print(f"K_1: {format(W[2], '08b')}{format(W[3], '08b')}")
    print(f"K_2: {format(W[4], '08b')}{format(W[5], '08b')}")


key_expansion(int(input("Enter the key: "), 2))
