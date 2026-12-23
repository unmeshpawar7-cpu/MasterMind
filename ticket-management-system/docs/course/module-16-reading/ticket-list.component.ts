// ticket-list.component.ts: an Angular component that shows the same page of tickets.
// For reading only (Module 16): you don't need Node.js to do the exercise in WORKSHEET.md.
import { Component, Input, OnInit } from "@angular/core";
import { HttpClient, HttpErrorResponse, HttpHeaders } from "@angular/common/http";

interface Page {
  items: { ticket_id: string; customer: string; estimate_hours: number; opened_on: string; status: string }[];
  total: number;
  limit: number;
  offset: number;
  next_offset: number | null;
}

@Component({
  selector: "app-ticket-list",
  template: `
    <select [(ngModel)]="status" (ngModelChange)="offset = 0; load()">
      <option *ngFor="let s of statuses">{{ s }}</option>
    </select>
    <p class="error" *ngIf="error">{{ error }}</p>
    <table><tbody>
      <tr *ngFor="let row of page?.items">
        <td>{{ row.ticket_id }}</td><td>{{ row.customer }}</td><td>{{ row.estimate_hours }}</td>
        <td>{{ row.opened_on }}</td><td>{{ row.status }}</td>
      </tr>
    </tbody></table>
    <button [disabled]="offset === 0" (click)="offset = offset - 10; load()">Previous</button>
    <button [disabled]="page?.next_offset === null" (click)="offset = page!.next_offset!; load()">Next</button>
  `,
})
export class TicketListComponent implements OnInit {
  @Input() token = "";
  statuses = ["all", "new", "in_progress", "resolved"];
  status = "all";
  offset = 0;
  page?: Page;
  error = "";

  constructor(private http: HttpClient) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    const params: Record<string, string> = { limit: "10", offset: String(this.offset) };
    if (this.status !== "all") params["status"] = this.status;
    this.http
      .get<Page>("http://127.0.0.1:8000/api/v1/tickets", {
        params,
        headers: new HttpHeaders({ Authorization: `Bearer ${this.token}` }),
      })
      .subscribe({
        next: (page) => { this.page = page; this.error = ""; },
        error: (e: HttpErrorResponse) => { this.error = e.error?.error?.message ?? "Something went wrong"; },
      });
  }
}
