BEGIN;
INSERT INTO categories(name) VALUES ('Кава'), ('Сніданки'), ('Десерти'), ('Холодні напої');
INSERT INTO dishes(category_id,name,price) VALUES
 (1,'Еспресо',55),(1,'Капучино',75),(1,'Флет-вайт',85),
 (2,'Сирники зі сметаною',165),(2,'Омлет із зеленню',145),
 (3,'Лимонний тарт',110),(3,'Брауні',95),(4,'Домашній лимонад',80);
INSERT INTO cafe_tables(seats) VALUES (2),(2),(4),(4),(4),(6);
INSERT INTO staff(name) VALUES ('Олена'),('Андрій'),('Софія');
COMMIT;
