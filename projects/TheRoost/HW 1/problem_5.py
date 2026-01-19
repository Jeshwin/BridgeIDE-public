codeword = input("Enter Codeword: ").upper()


def create_playfair_table(codeword):
    table = []
    for char in codeword:
        if ('J' in table and char == 'I') or ('I' in table and char == 'J'):
            continue
        if char not in table:
            table.append(char)
    for asci in range(ord('A'), ord('Z') + 1):
        char = chr(asci)
        if ('J' in table and char == 'I') or ('I' in table and char == 'J'):
            continue
        if char not in table:
            table.append(char)
    table = [table[i:i + 5] for i in range(0, 25, 5)]
    return table


key = create_playfair_table(codeword)

print("-----------KEY-----------")
for row in key:
    print(row)
print("---------END KEY---------")

plaintext = input("Enter Plaintext: ").upper().replace(" ", "")


def playfair_encode(plaintext, key):
    result = ""

    def playfair_bigram_convert(first: str, second: str) -> str:

        def find_char_index(char):
            for i, row in enumerate(key):
                if char in row:
                    return i, row.index(char)
            return 0, 0

        first_row, first_col = find_char_index(first)
        second_row, second_col = find_char_index(second)

        # Case 1: Same Row
        if first_row == second_row:
            return f"{key[first_row][(first_col+1)%5]}{key[second_row][(second_col+1)%5]}"
        # Case 2: Same Column
        elif first_col == second_col:
            return f"{key[(first_row+1)%5][first_col]}{key[(second_row+1)%5][second_col]}"
        # Case 3: Diagonals
        else:
            return f"{key[first_row][second_col]}{key[second_row][first_col]}"

    for i in range(0, len(plaintext) - 1, 2):
        first = plaintext[i]
        second = plaintext[i + 1]

        # Case 1: letters are the same
        if first == second:
            result += playfair_bigram_convert(first, 'X')
        else:
            result += playfair_bigram_convert(first, second)
    return result


ciphertext = playfair_encode(plaintext, key)
print(f"Ciphertext: {ciphertext}")
