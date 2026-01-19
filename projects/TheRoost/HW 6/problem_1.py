# ***** ElGamal Encryption *****
p = int(input("Enter p: "))
g = int(input("Enter g: "))

# Part a: Compute A given a
print("\n***** Part a *****")
a = int(input("Enter a: "))
A = pow(g, a, p)
print(f"A = {g}^{a} (mod {p}) = {A}")

# Part a: Compute (c_1, c_2) given b, m, and k
print("\n***** Part b *****")
b = int(input("Enter b: "))
B = pow(g, b, p)
print(f"B = {g}^{b} (mod {p}) = {B}")
m = int(input("Enter m: "))
k = int(input("Enter k: "))
print(f"c_1 = {g}^{k} (mod {p}) = {pow(g, k, p)}")
print(f"c_2 = {m}*{A}^{k} (mod {p}) = {m * pow(A, k, p) % p}")

# Part c: Compute m given new a, c_1, and c_2
print("\n***** Part c *****")
a = int(input("Enter new a: "))
A = pow(g, a, p)
print(f"A = {g}^{a} (mod {p}) = {A}")
c1 = int(input("Enter c_1: "))
c2 = int(input("Enter c_2: "))
c1_inv = pow(c1, -1 * a, p)
print(f"c_1^-1 = ({c1}^{a})^-1 (mod {p}) = {c1_inv}")
print(f"m = {c2}*{c1_inv} (mod {p}) = {c2 * c1_inv % p}")
