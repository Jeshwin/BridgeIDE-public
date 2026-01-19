import sympy

print("Form: log_g(x) for prime p")
p = int(input("Enter p: "))
g = int(input("Enter g: "))
x = int(input("Enter x: "))

log_val = sympy.ntheory.discrete_log(p, x, g)
print(f"log_{g}({x}) for prime {p}:", log_val)