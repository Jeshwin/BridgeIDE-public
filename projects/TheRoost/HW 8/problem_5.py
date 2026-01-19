N = int(input("Enter N: "))
e = int(input("Enter e: "))

D_1 = int(input("Enter D_1: "))
S_1 = int(input("Enter S_1: "))
V = pow(S_1, e, N)
print(f"S_1^e = {S_1}^{e} = {V}")
print(f"{V} = {D_1}?")
if V == D_1:
    print("Signature is valid")
else:
    print("Signature is invalid")


D_2 = int(input("Enter D_2: "))
S_2 = int(input("Enter S_2: "))
V = pow(S_2, e, N)
print(f"S_2^e = {S_2}^{e} = {V}")
print(f"{V} = {D_2}?")
if V == D_2:
    print("Signature is valid")
else:
    print("Signature is invalid")

D_3 = int(input("Enter D_3: "))
S_3 = int(input("Enter S_3: "))
V = pow(S_3, e, N)
print(f"S_3^e = {S_3}^{e} = {V}")
print(f"{V} = {D_3}?")
if V == D_3:
    print("Signature is valid")
else:
    print("Signature is invalid")