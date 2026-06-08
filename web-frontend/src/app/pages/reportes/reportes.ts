import { Component } from '@angular/core';
import { HttpClient, HttpClientModule } from '@angular/common/http';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ChangeDetectorRef } from '@angular/core';
@Component({
  selector: 'app-reportes',
  standalone: true,
  imports: [
    CommonModule,
    HttpClientModule,
    FormsModule
  ],
  templateUrl: './reportes.html',
  styleUrl: './reportes.scss',
})
export class Reportes {

  textoReconocido = '';

  respuestaIA = '';

  reporteIA = '';

  preguntaIA = '';

  grabando = false;

  constructor(
    private http: HttpClient,
    private cdr: ChangeDetectorRef
  ) {}

  descargarPDF(): void {

    window.open(
      'http://3.138.184.140:8000/api/reporte-pdf',
      '_blank'
    );

  }

  descargarExcel(): void {

    window.open(
      'http://3.138.184.140:8000/api/reporte-excel',
      '_blank'
    );

  }

  descargarBackup(): void {

    window.open(
      'http://3.138.184.140:8000/api/backup',
      '_blank'
    );

  }

  restaurarBackup(event: any): void {

    const archivo = event.target.files[0];

    if (!archivo) {
      return;
    }

    const formData = new FormData();

    formData.append(
      'archivo',
      archivo
    );

    this.http.post(
      'http://3.138.184.140:8000/api/restaurar-backup',
      formData
    ).subscribe({

      next: (resp) => {

        console.log(resp);

        alert(
          '✅ Backup restaurado correctamente'
        );

      },

      error: (err) => {

        console.error(err);

        alert(
          '❌ Error restaurando backup'
        );

      }

    });

  }

  iniciarGrabacion(): void {

    const SpeechRecognition =
      (window as any).webkitSpeechRecognition ||
      (window as any).SpeechRecognition;

    if (!SpeechRecognition) {

      alert(
        'SpeechRecognition no soportado'
      );

      return;

    }

    const recognition = new SpeechRecognition();

    recognition.lang = 'es-ES';

    recognition.continuous = false;

    recognition.interimResults = false;

    recognition.maxAlternatives = 1;

    this.grabando = true;

    recognition.onresult = (event: any) => {

      const texto =
        event.results[0][0].transcript;

      this.textoReconocido = texto;

      this.grabando = false;

      this.consultarIA(texto);

    };

    recognition.onerror = (event: any) => {

      console.error(event);

      this.grabando = false;

      alert(
        'Error exacto: ' + event.error
      );

    };

    recognition.onend = () => {

      this.grabando = false;

    };

    recognition.start();

  }

  consultarIA(
    pregunta?: string
  ): void {

    const texto =
      pregunta || this.preguntaIA;

    if (!texto) {

      alert(
        'Escriba una pregunta'
      );

      return;

    }

    this.http.post<any>(
      'http://3.138.184.140:8000/api/chat-ia',
      {
        pregunta: texto
      }
    )
    .subscribe({

      next: (resp) => {

        this.respuestaIA =
          resp.respuesta;

          this.cdr.detectChanges();

      },

      error: (err) => {

        console.error(err);

        alert(
          'Error consultando IA'
        );

      }

    });

  }

  generarReporteIA(): void {

    this.http.get<any>(
      'http://3.138.184.140:8000/api/reporte-inteligente'
    )
    .subscribe({

      next: (resp) => {

        this.reporteIA =
          resp.reporte;
          this.cdr.detectChanges();

      },

      error: (err) => {

        console.error(err);

        alert(
          'Error generando reporte IA'
        );

      }

    });

  }

}