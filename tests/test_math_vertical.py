"""tests/test_math_vertical.py — Test per il verticale di Matematica (Math Engine)."""

import math
import pytest


def derivative(f, x, h=1e-5):
    """Calcola la derivata numerica di f in x usando il metodo dei rapporti incrementali centrali."""
    return (f(x + h) - f(x - h)) / (2 * h)


def integrate_trapezoid(f, a, b, n=1000):
    """Calcola l'integrale definito di f tra a e b con il metodo dei trapezoidi."""
    h = (b - a) / n
    total = 0.5 * (f(a) + f(b))
    for i in range(1, n):
        total += f(a + i * h)
    return total * h


def newton_raphson(f, df, x0, tol=1e-7, max_iter=100):
    """Trova la radice di f usando il metodo di Newton-Raphson."""
    x = x0
    for _ in range(max_iter):
        fx = f(x)
        if abs(fx) < tol:
            return x
        dfx = df(x)
        if dfx == 0:
            break
        x = x - fx / dfx
    return x


def matrix_multiply(A, B):
    """Esegue il prodotto tra due matrici A e B (liste di liste)."""
    rows_A = len(A)
    cols_A = len(A[0])
    rows_B = len(B)
    cols_B = len(B[0])

    if cols_A != rows_B:
        raise ValueError("Dimensioni matrici non compatibili per la moltiplicazione")

    result = [[0.0 for _ in range(cols_B)] for _ in range(rows_A)]
    for i in range(rows_A):
        for j in range(cols_B):
            for k in range(cols_A):
                result[i][j] += A[i][k] * B[k][j]
    return result


def test_derivative():
    # f(x) = x^2 -> f'(x) = 2x. In x = 3, f'(3) = 6.
    f = lambda x: x**2
    d = derivative(f, 3.0)
    assert abs(d - 6.0) < 1e-4


def test_integrate_trapezoid():
    # int_0^1 x^2 dx = 1/3 ≈ 0.333333
    f = lambda x: x**2
    result = integrate_trapezoid(f, 0.0, 1.0, n=2000)
    assert abs(result - 1.0 / 3.0) < 1e-4


def test_newton_raphson():
    # f(x) = x^2 - 2 -> radice quadrata di 2 ≈ 1.4142135
    f = lambda x: x**2 - 2.0
    df = lambda x: 2.0 * x
    root = newton_raphson(f, df, 1.5)
    assert abs(root - math.sqrt(2.0)) < 1e-6


def test_matrix_multiply():
    A = [[1.0, 2.0], [3.0, 4.0]]
    B = [[5.0, 6.0], [7.0, 8.0]]
    # [[1*5+2*7, 1*6+2*8], [3*5+4*7, 3*6+4*8]] = [[19, 22], [43, 50]]
    res = matrix_multiply(A, B)
    assert res == [[19.0, 22.0], [43.0, 50.0]]
