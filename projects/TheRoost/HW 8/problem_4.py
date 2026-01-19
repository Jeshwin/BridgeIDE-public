# ***** RSA Digital Signature *****

# Part 1
p = int(input("Enter p: "))
q = int(input("Enter q: "))

N = p * q
print(f"N = {N}")

phi = (p - 1) * (q - 1)
print(f"phi(N) = {phi}")

e = int(input("Enter e: "))

d = pow(e, -1, phi)
print(f"d = {d}")

# Part 2
D = int(input("Enter a document to sign: "))
sig = pow(D, d, N)
print(f"Signature: {sig}")