# *** ElGamal Digital Signature ***
p = int(input("Enter p: "))
g = int(input("Enter g: "))

# Part 1: Find A given a
a = int(input('Enter a: '))
A = pow(g, a, p)
print(f"A = {A}")

# Part 2: Compute signature given D and k
D = int(input('Enter D: '))
k = int(input('Enter k: '))

S_1 = pow(g, k, p)
print(f"S_1 = {S_1}")
S_2 = ((D - a * S_1) * pow(k, -1, p-1)) % (p-1)
print(f"S_2 = {S_2}")