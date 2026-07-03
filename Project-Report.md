# Project Report: Visitor Management System

**Student Name:** Srinivas
**Department:** Computer Science
**College:** Engineering College
**Date:** July 2026

## 1. Introduction
Managing visitors in a corporate or educational setting has traditionally been done using paper logbooks. This approach is prone to errors, hard to search, and poses security risks. For my internship project, I developed a digital Visitor Management System (VMS) to streamline the process of tracking guests, clients, and interview candidates. This system provides a web interface where employees can schedule visits and security guards can check people in.

## 2. Objectives
The main objectives of this project were:
- To design a user-friendly interface for managing visitor data.
- To create a secure backend to store logs and user details.
- To eliminate the need for paper-based visitor tracking.
- To allow real-time monitoring of who is currently in the building.

## 3. Methodology
I chose to build this project as a web application using the following technologies:
- **Frontend:** Plain HTML, CSS, and vanilla JavaScript. I avoided heavy frameworks to keep the project simple and focus on core web concepts.
- **Backend:** Python with the Flask framework was used to build the API. Flask is lightweight and perfect for a project of this scale.
- **Database:** SQLite was used for data storage. It requires zero configuration and works well for small to medium applications.

The development process involved:
1. Designing the database tables (users, visitors, visits).
2. Building the backend routes to handle data insertion and retrieval.
3. Creating the HTML layouts for the dashboard, check-in screen, and reports.
4. Connecting the frontend to the backend using JavaScript `fetch` calls.

## 4. Screenshots
*(Add screenshots of your project here)*
- **Login Screen:** [Screenshot]
- **Dashboard:** [Screenshot]
- **Check-in Page:** [Screenshot]

## 5. Conclusion
The Visitor Management System was successfully developed and tested. It allows users to quickly log visitors, view active visits, and generate basic reports. Working on this project gave me practical experience in full-stack development, database design, and building RESTful APIs. 

## 6. Future Scope
If I had more time, I would like to add the following features:
- Email notifications to hosts when their visitor arrives.
- ID scanning or webcam integration to take visitor photos at check-in.
- Exporting reports to Excel or PDF format.
