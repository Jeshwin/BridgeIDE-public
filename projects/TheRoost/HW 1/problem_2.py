ciphertext = input("Enter Cyphertext: ").upper()
for i in range(26):
  plaintext = ""
  for letter in ciphertext:
    plaintext += chr((ord(letter) - ord('A') + i) % 26 + ord('A'))
  print(f"k = {i}, plaintext = {plaintext}")
