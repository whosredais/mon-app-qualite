package com.example;

/** Défauts intentionnels du lab : aucune donnée d'authentification réelle. */
public class App {
    public static void main(String[] args) {
        int x = 10;
        int y = 0;
        int z = x / y;
        System.out.println(z);
    }

    public static void afficherIdentifiantFictif() {
        String password = "admin123";
        System.out.println(password);
    }

    public static void afficherFin() {
        int a = 1;
        int b = 2;
        int c = 3;
        int d = 4;
        int e = 5;
        int f = 6;
        int g = 7;
        int h = 8;
        int i = 9;
        int j = 10;
        System.out.println("Fin");
    }

    // Défaut complémentaire : un masque nul efface toujours tous les bits.
    public static int masquerBits(int valeur) {
        return valeur & 0;
    }

    // Aucun service contacté : objet d'authentification factice pour l'analyse.
    public static java.net.PasswordAuthentication identifiantsFictifs() {
        return new java.net.PasswordAuthentication("lab-fictif", "admin123".toCharArray());
    }
}
