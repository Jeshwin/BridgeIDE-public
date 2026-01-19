def xor_binary_numbers(num1, num2):
    try:
        if set(num1+num2) == {'0', '1'}:
            if len(num1) == len(num2):
                return bin(int(num1, 2) ^ int(num2, 2))[2:]
            else:
                print("Error: Binary numbers must be of the same length")
        else:
            print("Error: Input is not a valid binary number")
    except ValueError:
        print("Error: Input is not a valid binary number")

# Take user input and call function
num1 = input("Enter c: ")
num2 = input("Enter m: ")
result = xor_binary_numbers(num1, num2)
if result:
    print(" ---> k:", result)
