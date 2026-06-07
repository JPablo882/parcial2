import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient, HttpClientModule } from '@angular/common/http';

@Component({
  selector: 'app-asistente-ia',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    HttpClientModule
  ],
  templateUrl: './asistente-ia.html',
  styleUrl: './asistente-ia.scss'
})
export class AsistenteIa {

  apiUrl = 'http://3.138.184.140:8000/api/cotizaciones';

  pregunta = '';

  cargando = false;

  mensajes: any[] = [];

  constructor(
    private http: HttpClient
  ) {}

  enviarPregunta() {

    if (!this.pregunta.trim()) {
      return;
    }

    const texto = this.pregunta;

    this.mensajes.push({
      tipo: 'usuario',
      texto
    });

    this.pregunta = '';

    this.cargando = true;

    this.http.post<any>(
      `${this.apiUrl}/chat-ia`,
      {
        pregunta: texto
      }
    ).subscribe({

      next: (resp) => {

        this.mensajes.push({
          tipo: 'ia',
          texto: resp.respuesta
        });

        this.cargando = false;
      },

      error: (err) => {

        console.error(err);

        this.mensajes.push({
          tipo: 'ia',
          texto: 'Error consultando la IA'
        });

        this.cargando = false;
      }

    });

  }

}