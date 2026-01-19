key = [['A', 'B', 'C', 'D', 'E'], ['F', 'G', 'H', 'I', 'K'],
       ['L', 'M', 'N', 'O', 'P'], ['Q', 'R', 'S', 'T', 'U'],
       ['V', 'W', 'X', 'Y', 'Z']]

input_str = input("Enter Polybius Cyphertext: ").upper().replace(" ", "")
i = 0
while i < len(input_str):
  row = int(input_str[i])
  col = int(input_str[i + 1])
  print(key[row - 1][col - 1], end="")
  i += 2
print("\n")
