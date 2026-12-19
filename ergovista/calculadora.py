"""Calculadora segura: no usa eval() y no tiene errores de decimales (0,1+0,2=0,3)."""
from decimal import Context, Decimal
from fractions import Fraction

OPERADORES = "+−×÷"
TECLAS = [
    ["C", "(", ")", "÷"],
    ["7", "8", "9", "×"],
    ["4", "5", "6", "−"],
    ["1", "2", "3", "+"],
    ["0", ",", "⌫", "="],
]
MAX_LARGO = 32


class ErrorCalculo(Exception):
    pass


class _Lector:
    """Lee la operación respetando la prioridad: paréntesis, × ÷ y después + −."""

    def __init__(self, texto):
        self.t, self.i = texto, 0

    def ver(self):
        return self.t[self.i] if self.i < len(self.t) else ""

    def tomar(self):
        c = self.ver()
        self.i += 1
        return c

    def suma(self):
        v = self.producto()
        while self.ver() and self.ver() in "+−":
            v = v + self.producto() if self.tomar() == "+" else v - self.producto()
        return v

    def producto(self):
        v = self.factor()
        while self.ver() and (self.ver() in "×÷(" or self.ver().isdigit()):
            op = self.tomar() if self.ver() in "×÷" else "×"  # 2(3) = 2×3
            n = self.factor()
            if op == "×":
                v *= n
            elif n == 0:
                raise ErrorCalculo("No se puede dividir entre 0")
            else:
                v /= n
        return v

    def factor(self):
        c = self.ver()
        if c == "−":
            self.tomar()
            return -self.factor()
        if c == "(":
            self.tomar()
            v = self.suma()
            if self.tomar() != ")":
                raise ErrorCalculo("Falta un paréntesis")
            return v
        num = ""
        while self.ver() and (self.ver().isdigit() or self.ver() == ","):
            num += self.tomar()
        if not any(x.isdigit() for x in num) or num.count(",") > 1:
            raise ErrorCalculo("Operación incompleta")
        return Fraction("0" + num.replace(",", ".") + ("0" if num.endswith(",") else ""))


def calcular(texto):
    lector = _Lector(texto)
    valor = lector.suma()
    if lector.ver():
        raise ErrorCalculo("Operación incompleta")
    return valor


def formatear(valor):
    if valor.denominator == 1 and abs(valor) < 10**15:
        return str(valor.numerator).replace("-", "−")
    d = Context(prec=12).divide(Decimal(valor.numerator), Decimal(valor.denominator))
    if 1e-6 <= abs(d) < 10**15:
        s = format(d, "f")
        s = s.rstrip("0").rstrip(".") if "." in s else s
    else:
        s = format(d.normalize(), "E")
    return s.replace("-", "−").replace(".", ",")


class Calculadora:
    def __init__(self):
        self.borrar_todo()

    def borrar_todo(self):
        self.texto, self.anterior, self.error, self.terminado = "", "", "", False

    def pulsar(self, tecla):
        if tecla not in sum(TECLAS, []):
            return
        self.error = ""
        if tecla == "C":
            self.borrar_todo()
        elif tecla == "⌫":
            self.texto = "" if "E" in self.texto else self.texto[:-1]
            self.terminado = False
        elif tecla == "=":
            self._igual()
        else:
            self._escribir(tecla)

    def _igual(self):
        if not self.texto or self.terminado:
            return
        try:
            resultado = formatear(calcular(self.texto))
        except ErrorCalculo as e:
            self.error = str(e)
            return
        self.anterior, self.texto, self.terminado = self.texto + " =", resultado, True

    def _escribir(self, tecla):
        if self.terminado:
            # Un operador sigue con el resultado; un número empieza otra cuenta.
            if tecla not in OPERADORES or "E" in self.texto:
                self.texto = ""
            self.terminado = False
        if len(self.texto) >= MAX_LARGO:
            return
        ultimo = self.texto[-1:]
        if tecla in OPERADORES:
            if tecla == "−" and ultimo and ultimo in "×÷":
                self.texto += tecla  # permite 2×−3
                return
            base = self.texto.rstrip(OPERADORES)  # cambia el operador anterior
            if base[-1:] in ("", "(") and tecla != "−":
                return
            self.texto = base
        if tecla == ",":
            numero = self.texto
            for s in OPERADORES + "()":
                numero = numero.split(s)[-1]
            if "," in numero:
                return
        self.texto += tecla
