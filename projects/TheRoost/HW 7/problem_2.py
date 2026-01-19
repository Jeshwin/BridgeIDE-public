N = int(input("Enter N: "))
e = int(input("Enter e: "))

print("-----Part a-----")
m = int(input("Enter m: "))
c = pow(m, e, N)
print(f"c = {c}")

print("-----Part b-----")
p = int(input("Enter p: "))
q = N // p
phi = (p - 1) * (q - 1)
print(f"phi({N}) = {p - 1} * {q - 1} = {phi}")
d = pow(e, -1, phi)
print(f"d = {d}")

print("-----Part c-----")
c = int(input("Enter c: "))
m = pow(c, d, N)
print(f"m = {m}")
